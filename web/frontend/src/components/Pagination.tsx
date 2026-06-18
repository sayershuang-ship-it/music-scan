import { ChevronLeft, ChevronRight } from "lucide-react";

interface Props {
  page: number;
  pages: number;
  total: number;
  limit: number;
  onChange: (page: number) => void;
}

export default function Pagination({ page, pages, total, limit, onChange }: Props) {
  const start = (page - 1) * limit + 1;
  const end = Math.min(page * limit, total);

  const pageNums = () => {
    const range: (number | "...")[] = [];
    const delta = 2;
    const left = page - delta;
    const right = page + delta;

    let prev: number | null = null;
    for (let i = 1; i <= pages; i++) {
      if (i === 1 || i === pages || (i >= left && i <= right)) {
        if (prev !== null && i - prev > 1) range.push("...");
        range.push(i);
        prev = i;
      }
    }
    return range;
  };

  if (pages <= 1) return null;

  return (
    <div className="flex items-center justify-between text-sm text-gray-400 mt-4">
      <span>
        顯示 {start}–{end}，共 {total.toLocaleString()} 筆
      </span>
      <div className="flex items-center gap-1">
        <button
          onClick={() => onChange(page - 1)}
          disabled={page === 1}
          className="p-1.5 rounded hover:bg-surface-600 disabled:opacity-30 disabled:cursor-not-allowed"
        >
          <ChevronLeft size={16} />
        </button>

        {pageNums().map((n, i) =>
          n === "..." ? (
            <span key={`e${i}`} className="px-2">…</span>
          ) : (
            <button
              key={n}
              onClick={() => onChange(n as number)}
              className={`w-8 h-8 rounded text-xs font-medium transition-colors ${
                n === page
                  ? "bg-accent text-white"
                  : "hover:bg-surface-600"
              }`}
            >
              {n}
            </button>
          )
        )}

        <button
          onClick={() => onChange(page + 1)}
          disabled={page === pages}
          className="p-1.5 rounded hover:bg-surface-600 disabled:opacity-30 disabled:cursor-not-allowed"
        >
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}
