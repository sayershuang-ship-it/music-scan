import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, X, Disc3, Music2 } from "lucide-react";
import { Link } from "react-router-dom";
import { getAlbums } from "../api/client";
import Pagination from "../components/Pagination";

const LIMIT = 60;
const SORT_OPTIONS = [
  { value: "album",       label: "專輯名" },
  { value: "artist",      label: "演出者" },
  { value: "track_count", label: "曲目數" },
];

export default function Albums() {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [sortBy, setSortBy] = useState("album");
  const [sortDir, setSortDir] = useState("asc");

  const { data, isLoading } = useQuery({
    queryKey: ["albums", { q, page, sortBy, sortDir }],
    queryFn: () => getAlbums({ q, page, limit: LIMIT, sort_by: sortBy, sort_dir: sortDir }),
    placeholderData: (prev) => prev,
  });

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Disc3 size={20} />
            專輯
          </h2>
          <p className="text-sm text-gray-500">{data ? `共 ${data.total.toLocaleString()} 張` : "載入中…"}</p>
        </div>

        <div className="flex items-center gap-2">
          <span className="text-xs text-gray-500">排序：</span>
          {SORT_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              onClick={() => {
                if (sortBy === opt.value) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
                else { setSortBy(opt.value); setSortDir("asc"); }
                setPage(1);
              }}
              className={`text-xs px-2 py-1 rounded border transition-colors ${
                sortBy === opt.value
                  ? "bg-accent/20 border-accent/50 text-accent-light"
                  : "border-surface-600 text-gray-400 hover:text-white"
              }`}
            >
              {opt.label} {sortBy === opt.value ? (sortDir === "asc" ? "↑" : "↓") : ""}
            </button>
          ))}
        </div>
      </div>

      <div className="relative mb-4">
        <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" />
        <input
          className="w-full bg-surface-800 border border-surface-600 rounded-lg pl-9 pr-9 py-2 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-accent"
          placeholder="搜尋專輯或演出者名稱…"
          value={q}
          onChange={(e) => { setQ(e.target.value); setPage(1); }}
        />
        {q && (
          <button onClick={() => { setQ(""); setPage(1); }} className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 hover:text-white">
            <X size={14} />
          </button>
        )}
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-16 text-gray-500">載入中…</div>
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-2">
            {data?.albums.map((album) => (
              <Link
                key={`${album.artist}||${album.album}`}
                to={`/artists/${encodeURIComponent(album.artist)}`}
                className="bg-surface-800 border border-surface-600 rounded-xl p-3 hover:border-accent/50 hover:bg-surface-700 transition-all group"
              >
                <div className="w-10 h-10 bg-surface-600 rounded-lg flex items-center justify-center mb-2 group-hover:bg-accent/20 transition-colors">
                  <Disc3 size={16} className="text-gray-400 group-hover:text-accent-light" />
                </div>
                <p className="text-sm font-medium text-gray-200 truncate" title={album.album}>
                  {album.album || <span className="italic text-gray-500">未知專輯</span>}
                </p>
                <p className="text-xs text-gray-500 truncate mt-0.5" title={album.artist}>
                  {album.artist}
                </p>
                <span className="text-xs text-gray-600 flex items-center gap-0.5 mt-1">
                  <Music2 size={10} /> {album.track_count}
                </span>
              </Link>
            ))}
          </div>

          {data && (
            <Pagination page={data.page} pages={data.pages} total={data.total} limit={LIMIT} onChange={setPage} />
          )}
        </>
      )}
    </div>
  );
}
