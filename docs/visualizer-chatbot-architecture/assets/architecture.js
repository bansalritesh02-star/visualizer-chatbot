(() => {
  const page = document.body.dataset.page;
  document.querySelectorAll(".topnav a[data-page]").forEach((link) => {
    if (link.dataset.page === page) link.classList.add("active");
  });

  if (window.mermaid) {
    const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    window.mermaid.initialize({
      startOnLoad: true,
      securityLevel: "loose",
      theme: dark ? "dark" : "default",
      flowchart: { htmlLabels: true, curve: "basis" },
      sequence: { useMaxWidth: true, wrap: true },
    });
  }
})();
