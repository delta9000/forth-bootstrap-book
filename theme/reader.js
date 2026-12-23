/* Progressive enhancements only: the manuscript works without JavaScript. */
(() => {
    "use strict";

    // mdBook 0.5.4 omits the ID prefix in the search field's description.
    // Repair only that known reference; leave newer templates untouched.
    const searchbar = document.getElementById("mdbook-searchbar");
    const searchResultsHeader = document.getElementById("mdbook-searchresults-header");
    if (searchbar && searchResultsHeader &&
        searchbar.getAttribute("aria-describedby") === "searchresults-header") {
        searchbar.setAttribute("aria-describedby", searchResultsHeader.id);
    }

    const main = document.querySelector("main");
    if (!main) return;

    // mdBook's document-level arrow shortcut prevents native code scrolling.
    // Stop it on the way up, even though book.js registered its listener first.
    // Leave the default action alone for scrolling, selection and editing;
    // keep the arrows local even at a scroll boundary or after a resize to fit.
    main.addEventListener("keydown", event => {
        if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
        if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
        if (event.target.closest("pre > code")) event.stopPropagation();
    });

    // A search link may land inside an optional implementation.
    const revealFragment = () => {
        let id;
        try { id = decodeURIComponent(location.hash.slice(1)); }
        catch { return; }
        if (!id) return;
        const target = document.getElementById(id);
        if (!target || !main.contains(target)) return;
        let opened = false;
        for (let parent = target.parentElement; parent; parent = parent.parentElement) {
            if (parent.tagName === "DETAILS" && !parent.open) {
                parent.open = true;
                opened = true;
            }
        }
        if (opened) target.scrollIntoView();
    };
    window.addEventListener("hashchange", revealFragment);
    revealFragment();

    // Print the complete manuscript, then restore the reader's disclosure state.
    const openedForPrint = new Set();
    window.addEventListener("beforeprint", () => {
        main.querySelectorAll("details:not([open])").forEach(details => {
            if (details.closest(".book-tools")) return;
            openedForPrint.add(details);
            details.open = true;
        });
    });
    window.addEventListener("afterprint", () => {
        openedForPrint.forEach(details => { details.open = false; });
        openedForPrint.clear();
    });

    // Keep captions outside the copied code, including in the print edition.
    main.querySelectorAll("pre > code").forEach((code, index) => {
        const classes = Array.from(code.classList);
        const source = classes.find(name => name.startsWith("file="));
        const chunk = classes.find(name => name.startsWith("chunk="));
        const excerpt = classes.find(name => name.startsWith("excerpt="));
        const stage = classes.includes("language-forth") &&
            classes.find(name => /^(step|run)=[a-z]+$/.test(name));
        if (!source && !chunk && !excerpt && !stage) return;
        const caption = document.createElement("div");
        caption.className = "book-listing-label";
        if (excerpt) {
            const range = classes.find(name => name.startsWith("lines="));
            caption.textContent = "Excerpt · " + excerpt.slice(8);
            if (range) caption.textContent += " · lines " + range.slice(6).replace("-", "–");
        } else if (chunk) caption.textContent = "Source chunk · " + chunk.slice(6);
        else if (source) caption.textContent = "Source · " + source.slice(5);
        else {
            const [kind, name] = stage.split("=");
            caption.textContent = kind === "step" ? `Add to ${name} · Keep these definitions` :
                name === "emit" ? "Run emit · First run line" :
                `Run ${name} · Replace the previous run line`;
            caption.id = `compiler-stage-${index}`;
            code.setAttribute("aria-describedby", caption.id);
        }
        code.parentElement.before(caption);
    });

    // The concatenated print edition needs neither controls nor navigation.
    const titles = main.querySelectorAll(":scope > h1");
    if (titles.length !== 1) return;

    // Leave future actions visible. Use the table's own headings to announce
    // the values in each revealed row, whether they are stacks or offsets.
    main.querySelectorAll(".stack-trace, .cursor-trace").forEach(trace => {
        const labels = Array.from(trace.querySelectorAll("thead th"), th => th.textContent.trim());
        const rows = Array.from(trace.querySelectorAll("tbody tr"));
        if (!rows.length) return;
        const controls = document.createElement("div");
        controls.className = "trace-controls";
        const step = document.createElement("button");
        const all = document.createElement("button");
        const status = document.createElement("span");
        status.setAttribute("role", "status");
        step.type = all.type = "button";
        step.textContent = "Step through";
        all.textContent = "Show all";
        all.hidden = true;
        controls.append(step, all, status);
        trace.prepend(controls);

        let current = -1;
        function show(index) {
            current = index;
            rows.forEach((row, i) => {
                row.classList.toggle("trace-current", i === index);
                row.classList.toggle("trace-pending", index >= 0 && i > index);
            });
            all.hidden = index < 0;
            step.textContent = index < 0 ? "Step through" :
                index === rows.length - 1 ? "Start again" : "Next step";
            if (index < 0) {
                status.textContent = "";
                return;
            }
            const parts = Array.from(rows[index].cells, (cell, i) => {
                const value = cell.textContent.trim().replace(/^—$/, "empty").replace(";", "semicolon");
                return i === 0 ? value : labels[i] + " " + value;
            });
            status.textContent = `Step ${index + 1} of ${rows.length}. `;
            const detail = document.createElement("span");
            detail.className = "trace-announcement";
            detail.textContent = parts.join(". ") + ".";
            status.append(detail);
        }
        step.addEventListener("click", () => show((current + 1) % rows.length));
        all.addEventListener("click", () => { show(-1); step.focus(); });
    });

    const sections = Array.from(main.querySelectorAll("h2[id]"));
    if (sections.length < 2) return;
    const nav = document.createElement("nav");
    nav.className = "book-tools";
    nav.setAttribute("aria-label", "Chapter navigation");
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = `In this chapter · ${sections.length} sections`;
    details.append(summary);
    const list = document.createElement("ol");
    sections.forEach(section => {
        const item = document.createElement("li");
        const link = document.createElement("a");
        link.href = `#${section.id}`;
        link.textContent = section.textContent.trim();
        item.append(link);
        list.append(item);
    });
    details.append(list);
    nav.append(details);
    // Keep the opening question with its examples and any answer disclosure.
    let opening = titles[0].nextElementSibling;
    if (opening?.matches("p")) {
        while (opening.nextElementSibling?.matches("pre, .book-listing-label, .table-wrapper, details")) {
            opening = opening.nextElementSibling;
        }
        opening.after(nav);
    } else {
        sections[0].before(nav);
    }
})();
