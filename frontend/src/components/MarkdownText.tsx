import React from "react";

function formatInline(text: string): React.ReactNode[] {
  const tokens = text.split(/(\*\*[^*]+\*\*|`[^`]+`|_[^_]+_)/g);
  return tokens.map((tok, i) => {
    if (tok.startsWith("**") && tok.endsWith("**")) {
      return (
        <strong key={i} className="font-semibold text-nexus-text">
          {tok.slice(2, -2)}
        </strong>
      );
    }
    if (tok.startsWith("`") && tok.endsWith("`")) {
      return (
        <code key={i} className="rounded bg-nexus-elevated px-1.5 py-0.5 font-mono text-[12px] text-cyan-400">
          {tok.slice(1, -1)}
        </code>
      );
    }
    if (tok.startsWith("_") && tok.endsWith("_")) {
      return (
        <em key={i} className="text-nexus-muted">
          {tok.slice(1, -1)}
        </em>
      );
    }
    return tok;
  });
}

export const MarkdownText: React.FC<{ content: string }> = ({ content }) => {
  const lines = content.split("\n");
  return (
    <div className="space-y-1.5 text-sm leading-relaxed text-nexus-text/90">
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={idx} className="h-1" />;
        if (trimmed.startsWith("### ")) {
          return (
            <h4 key={idx} className="pt-2 text-xs font-semibold uppercase tracking-wider text-cyan-400">
              {formatInline(trimmed.slice(4))}
            </h4>
          );
        }
        if (trimmed.startsWith("- ")) {
          return (
            <div key={idx} className="flex gap-2 pl-1">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-cyan-500/70" />
              <span>{formatInline(trimmed.slice(2))}</span>
            </div>
          );
        }
        return <p key={idx}>{formatInline(line)}</p>;
      })}
    </div>
  );
};
