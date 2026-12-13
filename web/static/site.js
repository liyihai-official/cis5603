// Language switch, command tabs and copy buttons. The page works without this file (in English).
(function () {
  var root = document.documentElement;
  var titles = {
    en: document.title,
    zh: "很多智能体同时搜索时，时间花在哪里？"
  };

  function setLang(lang, save) {
    if (lang !== "zh") lang = "en";
    root.setAttribute("data-lang", lang);
    root.setAttribute("lang", lang === "zh" ? "zh-CN" : "en");
    if (document.body.dataset.titleZh) titles.zh = document.body.dataset.titleZh;
    document.title = titles[lang];
    document.querySelectorAll("[data-set-lang]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-set-lang") === lang));
    });
    if (save) {
      try { localStorage.setItem("lang", lang); } catch (e) {}
      var u = new URL(location.href);
      if (u.searchParams.has("lang")) { u.searchParams.set("lang", lang); history.replaceState(null, "", u); }
    }
  }

  document.querySelectorAll("[data-set-lang]").forEach(function (b) {
    b.addEventListener("click", function () { setLang(b.getAttribute("data-set-lang"), true); });
  });
  setLang(root.getAttribute("data-lang"), false);

  // tabs
  document.querySelectorAll("[data-tabs]").forEach(function (box) {
    var tabs = box.querySelectorAll("[role=tab]");
    tabs.forEach(function (t) {
      t.addEventListener("click", function () {
        tabs.forEach(function (o) { o.setAttribute("aria-selected", String(o === t)); });
        box.querySelectorAll("[data-panel]").forEach(function (p) {
          p.hidden = p.getAttribute("data-panel") !== t.getAttribute("data-tab");
        });
      });
    });
    // open the Linux tab for visitors on Linux or macOS
    if (/Linux|Mac/.test(navigator.platform || "") && !/Win/.test(navigator.platform || "")) {
      var lin = box.querySelector('[data-tab="linux"]');
      if (lin) lin.click();
    }
  });

  // copy buttons on command blocks
  document.querySelectorAll("pre.cmd").forEach(function (pre) {
    if (!navigator.clipboard) return;
    var b = document.createElement("button");
    b.type = "button";
    b.className = "copy";
    b.textContent = root.getAttribute("data-lang") === "zh" ? "复制" : "copy";
    b.addEventListener("click", function () {
      navigator.clipboard.writeText(pre.innerText.trim()).then(function () {
        var zh = root.getAttribute("data-lang") === "zh";
        b.textContent = zh ? "已复制" : "copied";
        setTimeout(function () { b.textContent = zh ? "复制" : "copy"; }, 1400);
      });
    });
    pre.parentNode.appendChild(b);
  });
  document.querySelectorAll("[data-set-lang]").forEach(function (sw) {
    sw.addEventListener("click", function () {
      var zh = root.getAttribute("data-lang") === "zh";
      document.querySelectorAll(".copy").forEach(function (b) { b.textContent = zh ? "复制" : "copy"; });
    });
  });
})();
