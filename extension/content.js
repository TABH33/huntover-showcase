(async () => {
  const panel = await import(chrome.runtime.getURL("src/panel.js"));
  panel.start();
})();
