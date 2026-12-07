import React from "react";

// Jednostavan prikaz Markdown-a bez dangerouslySetInnerHTML, jer tekst piše model.

function inline(text: string): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|_[^_]+_)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.length > 2 && part.startsWith("_") && part.endsWith("_")) {
      return <em key={i}>{part.slice(1, -1)}</em>;
    }
    return part;
  });
}

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "list"; ordered: boolean; items: string[] }
  | { kind: "paragraph"; text: string };

function parse(markdown: string): Block[] {
  const blocks: Block[] = [];
  for (const raw of markdown.split("\n")) {
    const line = raw.trim();
    const last = blocks[blocks.length - 1];
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    const bullet = line.match(/^[-*]\s+(.*)$/);
    const numbered = line.match(/^\d+\.\s+(.*)$/);
    if (!line) {
      blocks.push({ kind: "paragraph", text: "" }); // prazan red razdvaja pasuse
    } else if (heading) {
      blocks.push({ kind: "heading", level: heading[1].length, text: heading[2] });
    } else if (bullet || numbered) {
      const item = (bullet ?? numbered)![1];
      if (last?.kind === "list" && last.ordered === !!numbered) last.items.push(item);
      else blocks.push({ kind: "list", ordered: !!numbered, items: [item] });
    } else if (last?.kind === "paragraph" && last.text) {
      last.text += " " + line;
    } else {
      blocks.push({ kind: "paragraph", text: line });
    }
  }
  return blocks.filter((block) => block.kind !== "paragraph" || block.text);
}

export default function Markdown({ content }: { content: string }) {
  return (
    <div className="space-y-3 text-white/90 leading-relaxed">
      {parse(content).map((block, i) => {
        if (block.kind === "heading") {
          const size = block.level <= 2 ? "text-xl" : "text-lg";
          return (
            <h4 key={i} className={`${size} font-bold text-white pt-1`}>
              {inline(block.text)}
            </h4>
          );
        }
        if (block.kind === "list") {
          const List = block.ordered ? "ol" : "ul";
          return (
            <List key={i} className={`${block.ordered ? "list-decimal" : "list-disc"} pl-6 space-y-1`}>
              {block.items.map((item, j) => (
                <li key={j}>{inline(item)}</li>
              ))}
            </List>
          );
        }
        return <p key={i}>{inline(block.text)}</p>;
      })}
    </div>
  );
}
