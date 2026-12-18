// FlClash 扩展脚本：机场订阅 + 日本家宽（VPN Gate）
// 用法：在 FlClash 里给你的机场订阅绑定本脚本（扩展 -> 脚本）。
// 机场订阅链接只留在 FlClash 本地，本脚本和日本池都不含机场凭据。
// 使用前把下面 GITHUB_USER 的值换成你的 GitHub 用户名（仓库名默认 vpngate-jp-pool）。
// 客户端内核需 >= Mihomo 1.19.34。
//
// 效果：
//   节点选择 -> 日本家宽（自动，家宽全灭断开，不降级成机场 IP）
//            -> 家宽手动（注册/登录时钉一个节点，全程不换）
//            -> 备胎-公共段（筑波公共中继，仅手动）
//            -> 前置（机场直连，仅手动）

const GITHUB_USER = "jackwu-cn";
const REPO = "vpngate-jp-pool";
const RAW_BASE =
  "https://raw.githubusercontent.com/" + GITHUB_USER + "/" + REPO + "/main/providers/";

const OUR_GROUPS = ["节点选择", "日本家宽", "家宽自动", "家宽手动", "备胎-公共段", "前置"];
const INFO_RE =
  /剩余|到期|过期|流量|订阅|购买|续费|官网|网址|邀请|返利|客服|工单|邮箱|群组|频道|通知|重置|套餐|倍率说明/i;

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
    .map(function (p) {
      return p && p.name;
    })
    .filter(function (name) {
      return (
        typeof name === "string" &&
        name.length > 0 &&
        !INFO_RE.test(name) &&
        name.indexOf("JP-") !== 0
      );
    });

  if (airportNodeNames.length === 0 && airportProviderNames.length === 0) {
    // 没识别到机场节点时不改配置，避免把可用订阅改坏。
    return config;
  }

  // 日本池 provider：经前置拉取、经前置拨号（dialer-proxy）。
  const providers = {};
  Object.keys(originalProviders).forEach(function (name) {
    if (name !== "jp-main" && name !== "jp-spare") providers[name] = originalProviders[name];
  });
  providers["jp-main"] = {
    type: "http",
    url: RAW_BASE + "jp-main.yaml",
    interval: 21600,
    path: "./providers/jp-main.yaml",
    proxy: "前置",
    override: { "dialer-proxy": "前置" },
    "health-check": { enable: false },
  };
  providers["jp-spare"] = {
    type: "http",
    url: RAW_BASE + "jp-spare.yaml",
    interval: 21600,
    path: "./providers/jp-spare.yaml",
    proxy: "前置",
    override: { "dialer-proxy": "前置" },
    "health-check": { enable: false },
  };
  config["proxy-providers"] = providers;

  const health = {
    url: "https://1.1.1.1/cdn-cgi/trace",
    "expected-status": 200,
    lazy: false,
  };

  const front = Object.assign({}, health, {
    name: "前置",
    type: "url-test",
    interval: 180,
    tolerance: 100,
  });
  if (airportNodeNames.length > 0) front.proxies = airportNodeNames;
  if (airportProviderNames.length > 0) front.use = airportProviderNames;

  const ourGroups = [
    {
      name: "节点选择",
      type: "select",
      proxies: ["日本家宽", "家宽手动", "备胎-公共段", "前置"],
    },
    Object.assign({}, health, {
      name: "日本家宽",
      type: "fallback",
      interval: 300,
      proxies: ["家宽自动", "REJECT"],
    }),
    Object.assign({}, health, {
      name: "家宽自动",
      type: "url-test",
      interval: 300,
      tolerance: 100,
      use: ["jp-main"],
    }),
    { name: "家宽手动", type: "select", use: ["jp-main"] },
    { name: "备胎-公共段", type: "select", use: ["jp-spare"] },
    front,
  ];

  const keptGroups = (Array.isArray(config["proxy-groups"]) ? config["proxy-groups"] : []).filter(
    function (g) {
      return g && OUR_GROUPS.indexOf(g.name) === -1;
    }
  );
  config["proxy-groups"] = ourGroups.concat(keptGroups);

  config.dns = {
    enable: true,
    ipv6: false,
    "enhanced-mode": "fake-ip",
    "fake-ip-range": "198.18.0.1/16",
    nameserver: [
      "https://8.8.8.8/dns-query#节点选择",
      "https://1.1.1.1/dns-query#节点选择",
    ],
    "proxy-server-nameserver": ["223.5.5.5", "8.8.8.8"],
    "default-nameserver": ["223.5.5.5"],
  };
  config.ipv6 = false;
  config.mode = "rule";
  config.rules = ["MATCH,节点选择"];

  return config;
}
