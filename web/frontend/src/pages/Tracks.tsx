import { useState, useCallback, useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Search, X, Filter } from "lucide-react";
import { getTracks } from "../api/client";
import TrackTable from "../components/TrackTable";
import Pagination from "../components/Pagination";

const STATUSES = ["OK", "RENAME", "MOVE", "NO_TAGS", "ERROR"];
const ISSUES = [
  { value: "missing_artist", label: "缺演出者" },
  { value: "missing_album",  label: "缺專輯" },
  { value: "missing_title",  label: "缺標題" },
  { value: "missing_track",  label: "缺曲目號" },
  { value: "no_tags",        label: "無標籤" },
  { value: "error",          label: "讀取錯誤" },
];
const LIMIT = 50;

export default function Tracks() {
  const [params, setParams] = useSearchParams();
  const qc = useQueryClient();

  const [q, setQ] = useState(params.get("q") ?? "");
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [issue, setIssue] = useState(params.get("issue") ?? "");
  const [page, setPage] = useState(1);
  const [sortBy, setSortBy] = useState("artist");
  const [sortDir, setSortDir] = useState("asc");
  const [showFilters, setShowFilters] = useState(false);

  // Sync external param changes (e.g. navigation from Dashboard)
  useEffect(() => {
    const s = params.get("status") ?? "";
    setStatus(s);
    setPage(1);
  }, [params.get("status")]);

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ["tracks", { q, status, issue, page, sortBy, sortDir }],
    queryFn: () => getTracks({ q, status, issue, page, limit: LIMIT, sort_by: sortBy, sort_dir: sortDir }),
    placeholderData: (prev) => prev,
  });

  const handleSort = useCallback((field: string) => {
    if (field === sortBy) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else { setSortBy(field); setSortDir("asc"); }
    setPage(1);
  }, [sortBy]);

  const handleSearch = (val: string) => { setQ(val); setPage(1); };
  const clearFilters = () => { setQ(""); setStatus(""); setIssue(""); setPage(1); };
  const hasFilters = !!q || !!status || !!issue;

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-xl font-bold text-white">音樂庫</h2>
          <p className="text-sm text-gray-500">
            {data ? `共 ${data.total.toLocaleString()} 首` : "載入中…"}
          </p>
        </div>
        <button
          onClick={() => setShowFilters((v) => !v)}
          className={`flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg border transition-colors ${
            showFilters || hasFilters
              ? "bg-accent/20 border-accent/50 text-accent-light"
              : "border-surface-600 text-gray-400 hover:text-white hover:border-surface-500"
          }`}
        >
          <Filter size={14} />
          篩選
          {hasFilters && <span className="bg-accent rounded-full w-4 h-4 flex items-center justify-center text-[10px] text-white">!</span>}
        </button>
      </div>

      {/* Search & Filters */}
      <div className="space-y-3 mb-4">
        <div className="relative">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" />
          <input
            className="w-full bg-surface-800 border border-surface-600 rounded-lg pl-9 pr-9 py-2 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-accent"
            placeholder="搜尋標題、演出者、專輯或檔案路徑…"
            value={q}
            onChange={(e) => handleSearch(e.target.value)}
          />
          {q && (
            <button onClick={() => handleSearch("")} className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 hover:text-white">
              <X size={14} />
            </button>
          )}
        </div>

        {showFilters && (
          <div className="bg-surface-800 border border-surface-600 rounded-lg p-3 flex flex-wrap gap-4">
            <div>
              <p className="text-xs text-gray-500 mb-2">狀態</p>
              <div className="flex flex-wrap gap-1.5">
                {STATUSES.map((s) => (
                  <button
                    key={s}
                    onClick={() => { setStatus((prev) => (prev === s ? "" : s)); setPage(1); }}
                    className={`px-2 py-0.5 text-xs rounded border transition-colors ${
                      status === s ? "bg-accent border-accent text-white" : "border-surface-500 text-gray-400 hover:text-white"
                    }`}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <p className="text-xs text-gray-500 mb-2">問題</p>
              <div className="flex flex-wrap gap-1.5">
                {ISSUES.map(({ value, label }) => (
                  <button
                    key={value}
                    onClick={() => { setIssue((prev) => (prev === value ? "" : value)); setPage(1); }}
                    className={`px-2 py-0.5 text-xs rounded border transition-colors ${
                      issue === value ? "bg-accent border-accent text-white" : "border-surface-500 text-gray-400 hover:text-white"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            {hasFilters && (
              <button onClick={clearFilters} className="self-end text-xs text-gray-500 hover:text-white flex items-center gap-1">
                <X size={12} /> 清除篩選
              </button>
            )}
          </div>
        )}
      </div>

      {/* Table */}
      <div className={`bg-surface-800 border border-surface-600 rounded-xl p-4 transition-opacity ${isFetching ? "opacity-70" : ""}`}>
        {isLoading ? (
          <div className="flex items-center justify-center py-12 text-gray-500">載入中…</div>
        ) : (
          <>
            <TrackTable
              tracks={data?.tracks ?? []}
              sortBy={sortBy}
              sortDir={sortDir}
              onSort={handleSort}
              onSaved={() => qc.invalidateQueries({ queryKey: ["tracks"] })}
            />
            {data && (
              <Pagination
                page={data.page}
                pages={data.pages}
                total={data.total}
                limit={LIMIT}
                onChange={setPage}
              />
            )}
          </>
        )}
      </div>
    </div>
  );
}
