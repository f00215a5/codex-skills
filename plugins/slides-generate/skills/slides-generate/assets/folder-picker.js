// Injected only for a live, loopback-hosted settings editor.
(() => {
  document.title = "__EDITOR_TITLE__";
  const button = document.getElementById("browse-folder");
  const label = button.querySelector("span");
  const field = document.getElementById("output-dir");
  const notice = document.getElementById("picker-status");
  const dialog = document.getElementById("setup");
  const modes = document.getElementById("output-options");
  const request = (action, keepalive=false) => fetch(action, {
    method:"POST", headers:{"X-Slides-Settings":"1"}, mode:"same-origin",
    credentials:"omit", cache:"no-store", referrerPolicy:"no-referrer", keepalive
  });
  const tell = text => {
    notice.textContent = text;
    notice.hidden = !text;
  };
  button.hidden = false;
  let revision = 0;
  function changed(){
    revision++;
    tell("");
  }
  dialog.addEventListener("close", changed);
  modes.addEventListener("change", changed);
  field.addEventListener("input", changed);
  button.onclick = async () => {
    if (button.disabled || field.disabled) return;
    const start = ++revision;
    const restoreFocus = document.activeElement === button;
    button.disabled = true;
    button.setAttribute("aria-busy","true");
    label.textContent = "選取中…";
    tell("請在系統視窗中選擇資料夾，按 Esc 可取消。");
    try {
      const response = await request("choose");
      if (!response.ok) throw Error();
      const {folder} = await response.json();
      if (start !== revision || !dialog.open || field.disabled) return;
      if (folder) {
        field.value = folder;
        field.dispatchEvent(new Event("input", {bubbles:true}));
        field.scrollLeft = field.scrollWidth;
      }
      tell("");
    } catch {
      if (start === revision && dialog.open) {
        button.hidden = true;
        field.dispatchEvent(new Event("input", {bubbles:true}));
        tell("無法開啟選擇視窗。請輸入完整路徑，或回到 Codex 輸入「我要調整設定」重新開啟。");
      }
    } finally {
      button.disabled = false;
      button.removeAttribute("aria-busy");
      label.textContent = "瀏覽";
      if (restoreFocus && dialog.open && !button.hidden && !field.disabled &&
          document.activeElement === document.body) button.focus({preventScroll:true});
    }
  };
  window.addEventListener("pagehide", () => {
    changed();
    request("close",true).catch(()=>{});
  });
})();
