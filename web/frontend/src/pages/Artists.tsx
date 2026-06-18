import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, X, Users, Music2, Disc3 } from "lucide-react";
import { Link } from "react-router-dom";
import { getArtists } from "../api/client";
import Pagination from "../components/Pagination";

const LIMIT = 60;
const SORT_OPTIONS = [
  { value: "name",        label: "名稱" },
  { value: "track_count", label: "曲目數" },
  { value: "album_count", label: "專輯數" },
];

export default function Artists() {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [sortBy, setSortBy] = useState("name");
  const [sortDir, setSortDir] = useState("asc");

  const { data, isLoading } = useQuery({
    queryKey: ["artists", { q, page, sortBy, sortDir }],
    queryFn: () => getArtists({ q, page, limit: LIMIT, sort_by: sortBy, sort_dir: sortDir }),
    placeholderData: (prev) => prev,
  });

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Users size={20} />
            演出者
          </h2>
          <p className="text-sm text-gray-500">{data ? `共 ${data.total.toLocaleString()} 位` : "載入中…"}</p>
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

      {/* Search */}
      <div className="relative mb-4">
        <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" />
        <input
          className="w-full bg-surface-800 border border-surface-600 rounded-lg pl-9 pr-9 py-2 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-accent"
          placeholder="搜尋演出者名稱…"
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
            {data?.artists.map((artist) => (
              <Link
                key={artist.name}
                to={`/artists/${encodeURIComponent(artist.name)}`}
                className="bg-surface-800 border border-surface-600 rounded-xl p-3 hover:border-accent/50 hover:bg-surface-700 transition-all group"
              >
                <div className="w-10 h-10 bg-surface-600 rounded-full flex items-center justify-center mb-2 group-hover:bg-accent/20 transition-colors">
                  <span className="text-lg">{artist.name[0]?.toUpperCase() ?? "?"}</span>
                </div>
                <p className="text-sm font-medium text-gray-200 truncate" title={artist.name}>
                  {artist.name}
                </p>
                <div className="flex items-center gap-3 mt-1">
                  <span className="text-xs text-gray-500 flex items-center gap-0.5">
                    <Music2 size={10} /> {artist.track_count}
                  </span>
                  <span className="text-xs text-gray-500 flex items-center gap-0.5">
                    <Disc3 size={10} /> {artist.album_count}
                  </span>
                </div>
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
