// mandately.dev: the header's "Search the docs" box (the DocsHome board). It reads search.json, which
// scripts/build_web.py writes from the docs' map (each page's address, title, section, opening words and headings), and
// lists the pages and headings that hold every word typed. Without JavaScript the box is a link to every section. On a
// phone (docs.css, 640 px and narrower) the header shows the board's Search button, which opens the box (DocsPhone).
// Local files only: the docs load nothing from another origin.
(function () {
  var link = document.querySelector("a.search[data-index]");
  if (!link || !window.fetch) return;
  var MAX = 8;

  function slug(words) {         // build_web.py `search_slug`: a heading's address from its words
    return words.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }

  fetch(link.getAttribute("data-index")).then(function (r) {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  }).then(function (index) {
    var pages = index.map(function (e) {
      var heads = e[4].map(function (h) {
        return typeof h === "string" ? { url: e[0] + "#" + slug(h), words: h } : { url: e[0] + "#" + h[0], words: h[1] };
      });
      return { url: e[0], title: e[1], section: e[2], heads: heads,
               all: [e[1], e[2], e[3]].concat(heads.map(function (h) { return h.words; })).join(" ").toLowerCase() };
    });
    var titles = {};             // a heading with a page's title (a landing's card for it): the page is the result
    pages.forEach(function (p) { titles[p.title.toLowerCase()] = true; });
    pages.forEach(function (p) {
      p.heads = p.heads.filter(function (h) { return !titles[h.words.toLowerCase()]; });
    });
    build(pages);
  }).catch(function () { /* no index: the box stays the link to every section */ });

  function build(pages) {
    var label = link.textContent, focused = document.activeElement === link;
    var box = el("div", "search"), input = el("input"), found = el("div", "found"), list = el("ul"),
        status = el("p", "sr"), name = el("label", "sr", label), key = el("kbd", "", "/");
    var opener = el("button", "search-open", "Search");
    box.setAttribute("role", "search");
    box.id = "search-box";
    opener.type = "button";
    opener.setAttribute("aria-controls", box.id);
    opener.setAttribute("aria-expanded", "false");
    input.id = "search-docs";
    name.htmlFor = input.id;
    input.type = "search";
    input.placeholder = label;
    input.autocomplete = "off";
    input.spellcheck = false;
    input.setAttribute("aria-keyshortcuts", "/");
    key.setAttribute("aria-hidden", "true");
    status.setAttribute("aria-live", "polite");
    found.hidden = true;
    found.appendChild(list);
    box.append(name, input, key, found, status);
    link.replaceWith(opener, box);
    if (focused) input.focus();

    function phone() { return opener.offsetParent !== null; }      // the button shows only where the box folds away

    function open(on) {
      box.classList.toggle("open", on);
      opener.setAttribute("aria-expanded", String(on));
    }
    function fold() {            // Escape on a phone: the box folds away and the button has the focus again
      if (!phone()) return;
      open(false);
      opener.focus();
    }
    opener.addEventListener("click", function () {
      var on = !box.classList.contains("open");
      open(on);
      if (on) input.focus();
    });

    function matches(query) {
      var words = query.toLowerCase().split(/\s+/).filter(Boolean), hits = [];
      function has(text) {
        text = text.toLowerCase();
        return words.every(function (w) { return text.indexOf(w) >= 0; });
      }
      var whole = query.trim().toLowerCase();
      pages.forEach(function (p, order) {
        if (has(p.title)) {
          hits.push({ url: p.url, words: p.title, hint: p.section, rank: p.title.toLowerCase() === whole ? 0 : 1, order: order });
        }
        p.heads.forEach(function (h) {
          if (has(h.words)) {
            hits.push({ url: h.url, words: h.words, hint: p.title, rank: h.words.toLowerCase() === whole ? 2 : 3, order: order });
          }
        });
        if (!has(p.title) && has(p.all) && !p.heads.some(function (h) { return has(h.words); })) {
          hits.push({ url: p.url, words: p.title, hint: p.section, rank: 4, order: order });
        }
      });
      return hits.sort(function (a, b) { return a.rank - b.rank || a.order - b.order; }).slice(0, MAX);
    }

    function show() {
      var query = input.value.trim();
      list.textContent = "";
      found.querySelectorAll("p").forEach(function (p) { p.remove(); });
      if (!query) {
        found.hidden = true;
        status.textContent = "";
        return;
      }
      var hits = matches(query);
      hits.forEach(function (hit) {
        var item = el("li"), a = el("a");
        a.href = hit.url;
        a.append(el("span", "words", hit.words), el("span", "hint", hit.hint));
        item.appendChild(a);
        list.appendChild(item);
      });
      if (!hits.length) {
        var none = el("p", "none", "No page matches “" + query + "”. Try another word, or see "), all = el("a", "", "every section");
        all.href = "/#every-section";
        none.append(all, ".");
        found.appendChild(none);
      }
      status.textContent = hits.length === 1 ? "1 result" : hits.length + " results";
      found.hidden = false;
    }

    function links() { return Array.prototype.slice.call(found.querySelectorAll("a")); }

    input.addEventListener("input", show);
    input.addEventListener("focus", show);
    input.addEventListener("keydown", function (e) {
      var first = links()[0];
      if (e.key === "ArrowDown" && first) {
        e.preventDefault();
        first.focus();
      } else if (e.key === "Enter" && first && list.contains(first)) {
        e.preventDefault();
        window.location.href = first.href;
      } else if (e.key === "Escape") {
        input.value = "";
        show();
        fold();
      }
    });
    found.addEventListener("keydown", function (e) {
      var all = links(), at = all.indexOf(document.activeElement);
      if (e.key === "ArrowDown" && at < all.length - 1) {
        e.preventDefault();
        all[at + 1].focus();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        (at > 0 ? all[at - 1] : input).focus();
      } else if (e.key === "Escape") {
        input.focus();
        found.hidden = true;
        fold();
      }
    });
    found.addEventListener("click", function (e) {
      if (e.target.closest("a")) found.hidden = true;     // a heading on this page: the page scrolls, the list closes
    });
    box.addEventListener("focusout", function (e) {
      if (!box.contains(e.relatedTarget)) found.hidden = true;    // on a phone the box stays open until its button
    });
    document.addEventListener("keydown", function (e) {
      var t = e.target;
      if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)) return;
      e.preventDefault();
      open(true);
      input.focus();
    });
  }
})();
