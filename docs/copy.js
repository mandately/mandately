// mandately.dev: a Copy button on each labelled code block, and the side menu opened at the current page. The page
// reads fully without them; the button stays hidden where the browser cannot copy. Local file only: the docs load
// nothing from another origin.
document.querySelectorAll("figure.code").forEach(function (fig) {
  var button = fig.querySelector("button.copy"), pre = fig.querySelector("pre");
  if (!button || !pre || !navigator.clipboard) return;
  button.hidden = false;
  button.addEventListener("click", function () {
    navigator.clipboard.writeText(pre.innerText.replace(/\n$/, "")).then(function () {
      button.textContent = "Copied";
      setTimeout(function () { button.textContent = "Copy"; }, 1600);
    }, function () {
      button.textContent = "Select the text to copy";
    });
  });
});

// The side menu scrolls in its own box (docs.css, 1240 px and wider): open it with the current page's link in the
// middle of that box, so a page low in the menu (a role's) shows where it is. Hidden below 1240 px, it scrolls nothing.
(function () {
  var side = document.querySelector("nav.side"), here = side && side.querySelector('[aria-current="page"]');
  if (!here || side.scrollHeight <= side.clientHeight) return;
  var at = here.getBoundingClientRect().top - side.getBoundingClientRect().top;
  side.scrollTop += at - (side.clientHeight - here.offsetHeight) / 2;
})();
