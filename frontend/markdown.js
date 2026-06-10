(function () {
  const BLOCK_START = [
    /^#{1,6}\s+/,
    /^```/,
    /^>\s?/,
    /^\s*[-*+]\s+/,
    /^\s*\d+[.)]\s+/,
    /^(?:-{3,}|\*{3,}|_{3,})\s*$/,
  ];

  function appendTextWithBreaks(parent, text) {
    const parts = text.split("\n");
    parts.forEach((part, index) => {
      if (index > 0) parent.append(document.createElement("br"));
      if (part) parent.append(document.createTextNode(part));
    });
  }

  function safeLink(url) {
    try {
      const parsed = new URL(url, window.location.href);
      if (["http:", "https:", "mailto:"].includes(parsed.protocol)) {
        return parsed.href;
      }
    } catch {
      return null;
    }
    return null;
  }

  function appendInline(parent, text) {
    const patterns = [
      {
        regex: /\*\*([\s\S]+?)\*\*/,
        create(match) {
          const strong = document.createElement("strong");
          appendInline(strong, match[1]);
          return strong;
        },
      },
      {
        regex: /__([\s\S]+?)__/,
        create(match) {
          const strong = document.createElement("strong");
          appendInline(strong, match[1]);
          return strong;
        },
      },
      {
        regex: /~~([\s\S]+?)~~/,
        create(match) {
          const del = document.createElement("del");
          appendInline(del, match[1]);
          return del;
        },
      },
      {
        regex: /`([^`\n]+)`/,
        create(match) {
          const code = document.createElement("code");
          code.textContent = match[1];
          return code;
        },
      },
      {
        regex: /\[([^\]]+)]\(([^)\s]+)\)/,
        create(match) {
          const href = safeLink(match[2]);
          if (!href) return document.createTextNode(match[0]);
          const link = document.createElement("a");
          link.href = href;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          appendInline(link, match[1]);
          return link;
        },
      },
      {
        regex: /\*([^*\n]+)\*/,
        create(match) {
          const em = document.createElement("em");
          appendInline(em, match[1]);
          return em;
        },
      },
      {
        regex: /_([^_\n]+)_/,
        create(match) {
          const em = document.createElement("em");
          appendInline(em, match[1]);
          return em;
        },
      },
      {
        regex: /https?:\/\/[^\s<]+/,
        create(match) {
          const href = safeLink(match[0]);
          if (!href) return document.createTextNode(match[0]);
          const link = document.createElement("a");
          link.href = href;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = match[0];
          return link;
        },
      },
    ];

    let remaining = text;
    while (remaining) {
      let selected = null;

      for (const pattern of patterns) {
        const match = pattern.regex.exec(remaining);
        if (!match) continue;
        if (!selected || match.index < selected.match.index) {
          selected = { pattern, match };
        }
      }

      if (!selected) {
        appendTextWithBreaks(parent, remaining);
        break;
      }

      if (selected.match.index > 0) {
        appendTextWithBreaks(
          parent,
          remaining.slice(0, selected.match.index)
        );
      }
      parent.append(selected.pattern.create(selected.match));
      remaining = remaining.slice(
        selected.match.index + selected.match[0].length
      );
    }
  }

  function splitTableRow(line) {
    return line
      .trim()
      .replace(/^\|/, "")
      .replace(/\|$/, "")
      .split("|")
      .map((cell) => cell.trim());
  }

  function isTableDivider(line) {
    const cells = splitTableRow(line);
    return (
      cells.length > 0 &&
      cells.every((cell) => /^:?-{3,}:?$/.test(cell))
    );
  }

  function isBlockStart(lines, index) {
    const line = lines[index] || "";
    if (BLOCK_START.some((pattern) => pattern.test(line))) return true;
    return (
      line.includes("|") &&
      index + 1 < lines.length &&
      isTableDivider(lines[index + 1])
    );
  }

  function renderTable(lines, startIndex) {
    const wrapper = document.createElement("div");
    wrapper.className = "markdown-table-wrap";
    const table = document.createElement("table");
    const thead = document.createElement("thead");
    const tbody = document.createElement("tbody");
    const headerRow = document.createElement("tr");

    splitTableRow(lines[startIndex]).forEach((cell) => {
      const th = document.createElement("th");
      appendInline(th, cell);
      headerRow.append(th);
    });
    thead.append(headerRow);

    let index = startIndex + 2;
    while (index < lines.length && lines[index].trim() && lines[index].includes("|")) {
      const row = document.createElement("tr");
      splitTableRow(lines[index]).forEach((cell) => {
        const td = document.createElement("td");
        appendInline(td, cell);
        row.append(td);
      });
      tbody.append(row);
      index += 1;
    }

    table.append(thead, tbody);
    wrapper.append(table);
    return { node: wrapper, nextIndex: index };
  }

  function renderMarkdown(target, markdown) {
    const fragment = document.createDocumentFragment();
    const lines = String(markdown || "").replace(/\r\n?/g, "\n").split("\n");
    let index = 0;

    while (index < lines.length) {
      const line = lines[index];
      if (!line.trim()) {
        index += 1;
        continue;
      }

      const fence = /^```([\w-]*)\s*$/.exec(line);
      if (fence) {
        const codeLines = [];
        index += 1;
        while (index < lines.length && !/^```\s*$/.test(lines[index])) {
          codeLines.push(lines[index]);
          index += 1;
        }
        if (index < lines.length) index += 1;

        const pre = document.createElement("pre");
        const code = document.createElement("code");
        if (fence[1]) code.className = `language-${fence[1]}`;
        code.textContent = codeLines.join("\n");
        pre.append(code);
        fragment.append(pre);
        continue;
      }

      const heading = /^(#{1,6})\s+(.+)$/.exec(line);
      if (heading) {
        const element = document.createElement(`h${heading[1].length}`);
        appendInline(element, heading[2]);
        fragment.append(element);
        index += 1;
        continue;
      }

      if (/^(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
        fragment.append(document.createElement("hr"));
        index += 1;
        continue;
      }

      if (
        line.includes("|") &&
        index + 1 < lines.length &&
        isTableDivider(lines[index + 1])
      ) {
        const tableResult = renderTable(lines, index);
        fragment.append(tableResult.node);
        index = tableResult.nextIndex;
        continue;
      }

      if (/^>\s?/.test(line)) {
        const quoteLines = [];
        while (index < lines.length && /^>\s?/.test(lines[index])) {
          quoteLines.push(lines[index].replace(/^>\s?/, ""));
          index += 1;
        }
        const quote = document.createElement("blockquote");
        appendInline(quote, quoteLines.join("\n"));
        fragment.append(quote);
        continue;
      }

      const unordered = /^\s*[-*+]\s+/.test(line);
      const ordered = /^\s*\d+[.)]\s+/.test(line);
      if (unordered || ordered) {
        const list = document.createElement(ordered ? "ol" : "ul");
        const pattern = ordered ? /^\s*\d+[.)]\s+(.+)$/ : /^\s*[-*+]\s+(.+)$/;

        while (index < lines.length) {
          const item = pattern.exec(lines[index]);
          if (!item) break;
          const listItem = document.createElement("li");
          appendInline(listItem, item[1]);
          list.append(listItem);
          index += 1;
        }
        fragment.append(list);
        continue;
      }

      const paragraphLines = [line];
      index += 1;
      while (
        index < lines.length &&
        lines[index].trim() &&
        !isBlockStart(lines, index)
      ) {
        paragraphLines.push(lines[index]);
        index += 1;
      }
      const paragraph = document.createElement("p");
      appendInline(paragraph, paragraphLines.join("\n"));
      fragment.append(paragraph);
    }

    target.replaceChildren(fragment);
  }

  window.MarkdownRenderer = { render: renderMarkdown };
})();
