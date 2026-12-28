// Behaviour shared by every lesson page: reading bar, section links, fade-in and Copy buttons.
(() => {
  const bar = document.getElementById("progress");
  const nav = document.getElementById("topnav");
  const waiting = new Set(document.querySelectorAll(".reveal"));

  const update = () => {
    const root = document.documentElement;
    const room = root.scrollHeight - root.clientHeight;
    if (bar) bar.style.width = `${room > 0 ? (100 * root.scrollTop) / room : 0}%`;
    if (nav) nav.classList.toggle("show", root.scrollTop > 400);
    // A section fades in as soon as any part of it is near the screen, however tall it is.
    for (const block of waiting) {
      const box = block.getBoundingClientRect();
      if (box.top < innerHeight && box.bottom > 0) {
        block.classList.add("in");
        waiting.delete(block);
      }
    }
  };
  for (const event of ["scroll", "resize", "load"]) addEventListener(event, update, { passive: true });
  update();

  for (const block of document.querySelectorAll(".code, .term")) {
    const head = block.querySelector(".bar, .tbar");
    const pre = block.querySelector("pre");
    if (!head || !pre) continue;
    const button = Object.assign(document.createElement("button"), { type: "button", className: "copybtn", textContent: "Copy" });
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(pre.innerText);
        button.textContent = "Copied";
      } catch {
        getSelection().selectAllChildren(pre);
        button.textContent = "Selected";
      }
      button.classList.add("done");
      setTimeout(() => {
        button.textContent = "Copy";
        button.classList.remove("done");
      }, 1500);
    });
    head.append(button);
  }
})();
