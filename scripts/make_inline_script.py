#!/usr/bin/env python3
"""Embed the JP pool into a FlClash extension script (no hosting needed).

Reads providers/jp-main.yaml + jp-spare.yaml and writes a self-contained
JS script with inline proxy-providers. The airport subscription stays
local in FlClash; this script contains only public VPN Gate nodes.
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import subprocess
import tempfile

try:
    import yaml
except ImportError:
    raise SystemExit("PyYAML required: pip install pyyaml")

TEMPLATE = r'''// FlClash 扩展脚本：机场订阅 + 日本家宽（VPN Gate，节点内嵌版）
// 生成时间：__GENERATED_AT__（主池 __MAIN_N__ 个住宅节点，备胎 __SPARE_N__ 个公共段）
// 用法：FlClash 里给机场订阅绑定本脚本（扩展 -> 脚本 -> 文件导入），
// 选中脚本后重新应用配置。机场订阅只留在本地，本脚本不含机场凭据。
// 适配 FlClash 0.9.6（Concord 内核）与 0.9.5（Mihomo 内核）：VPN Gate 的
// v1 客户端证书已被同密钥、同主体重签为 v3，否则 Concord 报
// UnsupportedCertVersion。池子衰减后用新生成的脚本文件覆盖导入即可。
// 节点选择 -> 日本家宽（自动，全灭断开）/ 家宽手动（钉 IP）/ 备胎-公共段 / 前置
// 延迟优化：前置组可手动钉离日本近的机场节点（日本/台湾/香港/新加坡），
// 别让自动测速选到欧美节点绕远路；默认仍是前置自动。
// 分流：国内站点/IP 直连，其余走节点选择，不是全局代理。

const JP_MAIN = __JP_MAIN_JSON__;
const JP_SPARE = __JP_SPARE_JSON__;
const OUR_GROUPS = ["节点选择", "日本家宽", "家宽自动", "家宽手动", "备胎-公共段", "前置", "前置自动"];
const INFO_RE =
  /剩余|到期|过期|流量|订阅|购买|续费|官网|网址|邀请|返利|客服|工单|邮箱|群组|频道|通知|重置|套餐/i;

function main(config) {
  if (!config || typeof config !== "object") return config;
  const originalProxies = Array.isArray(config.proxies) ? config.proxies : [];
  const originalProviders =
    config["proxy-providers"] && typeof config["proxy-providers"] === "object"
      ? config["proxy-providers"]
      : {};
  const airportProviderNames = Object.keys(originalProviders).filter(function (name) {
    return name !== "jp-main" && name !== "jp-spare";
  });
  const airportNodeNames = originalProxies
    .map(function (p) { return p && p.name; })
    .filter(function (name) {
      return typeof name === "string" && name.length > 0 &&
        !INFO_RE.test(name) && name.indexOf("JP-") !== 0;
    });
  if (airportNodeNames.length === 0 && airportProviderNames.length === 0) return config;

  const providers = {};
  Object.keys(originalProviders).forEach(function (name) {
    if (name !== "jp-main" && name !== "jp-spare") providers[name] = originalProviders[name];
  });
  providers["jp-main"] = {
    type: "inline",
    payload: JP_MAIN,
    override: { "dialer-proxy": "前置" },
    "health-check": { enable: false },
  };
  providers["jp-spare"] = {
    type: "inline",
    payload: JP_SPARE,
    override: { "dialer-proxy": "前置" },
    "health-check": { enable: false },
  };
  config["proxy-providers"] = providers;

  const health = { url: "https://www.gstatic.com/generate_204", "expected-status": 204, lazy: false };
  const frontAuto = Object.assign({}, health, {
    name: "前置自动", type: "url-test", interval: 180, tolerance: 50,
  });
  if (airportNodeNames.length > 0) frontAuto.proxies = airportNodeNames;
  if (airportProviderNames.length > 0) frontAuto.use = airportProviderNames;
  const front = { name: "前置", type: "select", proxies: ["前置自动"].concat(airportNodeNames) };
  if (airportProviderNames.length > 0) front.use = airportProviderNames;

  const ourGroups = [
    { name: "节点选择", type: "select",
      proxies: ["日本家宽", "家宽手动", "备胎-公共段", "前置"] },
    Object.assign({}, health, { name: "日本家宽", type: "fallback",
      interval: 300, proxies: ["家宽自动", "REJECT"] }),
    Object.assign({}, health, { name: "家宽自动", type: "url-test",
      interval: 180, tolerance: 30, use: ["jp-main"] }),
    { name: "家宽手动", type: "select", use: ["jp-main"] },
    { name: "备胎-公共段", type: "select", use: ["jp-spare"] },
    front,
    frontAuto,
  ];
  const kept = (Array.isArray(config["proxy-groups"]) ? config["proxy-groups"] : [])
    .filter(function (g) { return g && OUR_GROUPS.indexOf(g.name) === -1; });
  config["proxy-groups"] = ourGroups.concat(kept);

  config.dns = {
    enable: true, ipv6: false, "enhanced-mode": "fake-ip",
    "fake-ip-range": "198.18.0.1/16",
    "fake-ip-filter": ["*.lan", "*.local", "+.msftconnecttest.com", "+.msftncsi.com"],
    nameserver: ["https://8.8.8.8/dns-query#节点选择",
                 "https://1.1.1.1/dns-query#节点选择"],
    "nameserver-policy": {
      "geosite:cn": ["223.5.5.5", "119.29.29.29"],
      "geosite:private": ["223.5.5.5"],
    },
    "proxy-server-nameserver": ["223.5.5.5", "8.8.8.8"],
    "default-nameserver": ["223.5.5.5"],
  };
  config.ipv6 = false;
  config.mode = "rule";
  // 分流：局域网与国内站点/IP 直连，其余走节点选择（默认日本家宽）。
  config.rules = [
    "GEOSITE,private,DIRECT",
    "GEOSITE,cn,DIRECT",
    "GEOIP,private,DIRECT,no-resolve",
    "GEOIP,CN,DIRECT,no-resolve",
    "MATCH,节点选择",
  ];
  return config;
}
'''


_CERT_CACHE = {}


def upgrade_cert_v3(cert_pem, key_pem):
    """Reissue a v1 client cert as v3 with the same key and subject.

    VPN Gate ships one generic self-signed v1 client certificate for every
    node. Mihomo accepts it; FlClash 0.9.6's Concord core rejects v1 certs
    (UnsupportedCertVersion). The original is self-signed and not chained
    to the configured CA, so re-signing the same key/subject as v3 keeps
    the identity the server sees while satisfying the new parser.
    """
    cache_key = hashlib.sha256((cert_pem + key_pem).encode()).hexdigest()
    if cache_key in _CERT_CACHE:
        return _CERT_CACHE[cache_key]
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        (td / "cert.pem").write_text(cert_pem)
        (td / "key.pem").write_text(key_pem)
        text = subprocess.run(
            ["openssl", "x509", "-in", str(td / "cert.pem"), "-noout", "-text"],
            capture_output=True, text=True, check=True).stdout
        if "Version: 3" in text:
            _CERT_CACHE[cache_key] = cert_pem
            return cert_pem
        subject = subprocess.run(
            ["openssl", "x509", "-in", str(td / "cert.pem"), "-noout",
             "-subject", "-nameopt", "RFC2253"],
            capture_output=True, text=True, check=True).stdout.strip()
        subject = subject.removeprefix("subject=")
        subj = "/" + "/".join(reversed(subject.split(",")))
        (td / "ext.cnf").write_text(
            "basicConstraints=CA:FALSE\n"
            "keyUsage=digitalSignature,keyEncipherment\n"
            "extendedKeyUsage=clientAuth\n"
            "subjectKeyIdentifier=hash\n"
            "authorityKeyIdentifier=keyid:always\n")
        subprocess.run(
            ["openssl", "req", "-new", "-key", str(td / "key.pem"),
             "-subj", subj, "-out", str(td / "csr.pem")],
            capture_output=True, text=True, check=True)
        subprocess.run(
            ["openssl", "x509", "-req", "-in", str(td / "csr.pem"),
             "-signkey", str(td / "key.pem"), "-days", "3650", "-sha256",
             "-extfile", str(td / "ext.cnf"), "-out", str(td / "cert-v3.pem")],
            capture_output=True, text=True, check=True)
        upgraded = (td / "cert-v3.pem").read_text()
    _CERT_CACHE[cache_key] = upgraded
    return upgraded


def load_proxies(path):
    data = yaml.safe_load(pathlib.Path(path).read_text(encoding="utf-8"))
    proxies = data.get("proxies") or []
    if not proxies:
        raise SystemExit(f"no proxies in {path}")
    return proxies


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", default="providers/jp-main.yaml")
    ap.add_argument("--spare", default="providers/jp-spare.yaml")
    ap.add_argument("--out", default="flclash-jp-inline.js")
    ap.add_argument("--client", choices=("flclash", "verge"), default="flclash")
    args = ap.parse_args()

    main_pool = load_proxies(args.main)
    spare_pool = load_proxies(args.spare)
    for proxy in main_pool + spare_pool:
        if proxy.get("cert") and proxy.get("key"):
            proxy["cert"] = upgrade_cert_v3(proxy["cert"], proxy["key"])
    generated = datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M CST")
    out = (TEMPLATE
           .replace("__GENERATED_AT__", generated)
           .replace("__MAIN_N__", str(len(main_pool)))
           .replace("__SPARE_N__", str(len(spare_pool)))
           .replace("__JP_MAIN_JSON__", json.dumps(main_pool, ensure_ascii=False))
           .replace("__JP_SPARE_JSON__", json.dumps(spare_pool, ensure_ascii=False)))
    if args.client == "verge":
        out = (out
               .replace("// FlClash 扩展脚本：机场订阅 + 日本家宽（VPN Gate，节点内嵌版）",
                        "// Clash Verge Rev 扩展脚本：机场订阅 + 日本家宽（VPN Gate，节点内嵌版）")
               .replace("// 用法：FlClash 里给机场订阅绑定本脚本（扩展 -> 脚本 -> 文件导入），\n// 选中脚本后重新应用配置。机场订阅只留在本地，本脚本不含机场凭据。",
                        "// 用法：Clash Verge Rev 订阅页右键机场订阅 -> 编辑脚本，粘贴本文件全部内容保存；\n// 或粘贴到全局扩展脚本并启用。保存后重新点选订阅/重启内核生效。\n// 机场订阅只留在本地，本脚本不含机场凭据。内核需 Mihomo >= 1.19.34。")
               .replace("function main(config) {",
                        "function main(config, profileName) {"))
    pathlib.Path(args.out).write_text(out, encoding="utf-8")
    print(f"{args.out}: main={len(main_pool)} spare={len(spare_pool)} bytes={len(out)}")


if __name__ == "__main__":
    main()
