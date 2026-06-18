import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";
import { getDuplicates } from "../api/client";
import StatusBadge from "../components/StatusBadge";
import TagEditor from "../components/TagEditor";
import { Track } from "../api/client";
import Pagination from "../components/Pagination";

const LIMIT = 20;

export default function Duplicates() {
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [editing, setEditing] = useState<Track | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["duplicates", page],
    queryFn: () => getDuplicates(page, LIMIT),
    placeholderData: (prev) => prev,
  });

  const toggle = (key: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      next.has(key) ? next.delete(key) : next.add(key);
      return next;
    });

  return (
    <div className="p-6">
      <div className="mb-6">
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <Copy size={20} className="text-yellow-400" />
          重複檔案
        </h2>
        <p className="text-sm text-gray-500 mt-0.5">
          {isLoading ? "載入中…" : `共 ${data?.total.toLocaleString()} 組重複`}
        </p>
      </div>

      <div className="bg-surface-800 border border-surface-600 rounded-xl p-2 mb-4">
        <p className="text-xs text-gray-500 px-2 py-1.5">
          重複判斷依據：演出者 + 專輯 + 標題 三者完全相同。系統已依音質（位元率、格式）建議保留最佳版本，但您可以手動確認並刪除不需要的版本。
        </p>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-16 text-gray-500">載入中…</div>
      ) : (
        <>
          <div className="space-y-2">
            {data?.groups.map((group) => {
              const isExpanded = expanded.has(group.key);
              return (
                <div key={group.key} className="bg-surface-800 border border-surface-600 rounded-xl overflow-hidden">
                  <button
                    className="w-full flex items-center gap-3 p-4 hover:bg-surface-700 transition-colors text-left"
                    onClick={() => toggle(group.key)}
                  >
                    <div className="flex-1 min-w-0">
                      <p className="font-medium text-white truncate">{group.title || "未知標題"}</p>
                      <div className="flex items-center gap-2 mt-0.5">
                        <span className="text-xs text-gray-400">{group.artist}</span>
                        {group.album && <span className="text-xs text-gray-600">· {group.album}</span>}
                      </div>
                    </div>
                    <span className="bg-yellow-900/60 text-yellow-300 border border-yellow-700/50 text-xs px-2 py-0.5 rounded shrink-0">
                      {group.tracks.length} 個版本
                    </span>
                    {isExpanded ? (
                      <ChevronDown size={16} className="text-gray-400 shrink-0" />
                    ) : (
                      <ChevronRight size={16} className="text-gray-400 shrink-0" />
                    )}
                  </button>

                  {isExpanded && (
                    <div className="border-t border-surface-600 divide-y divide-surface-700">
                      {group.tracks.map((track, i) => (
                        <div key={track.path + i} className="flex items-center gap-3 px-4 py-3 hover:bg-surface-700 transition-colors">
                          {i === 0 && (
                            <span className="text-xs bg-green-900/60 text-green-300 border border-green-700/50 px-1.5 py-0.5 rounded shrink-0">
                              最佳
                            </span>
                          )}
                          {i > 0 && (
                            <span className="text-xs bg-gray-700/60 text-gray-400 border border-gray-600/50 px-1.5 py-0.5 rounded shrink-0">
                              重複
                            </span>
                          )}
                          <div className="flex-1 min-w-0">
                            <p className="text-sm text-gray-200 truncate">{track.path}</p>
                            <div className="flex items-center gap-3 mt-0.5">
                              <StatusBadge status={track.status} small />
                              {track.ext && (
                                <span className={`text-xs font-mono ${track.ext === ".m4a" ? "text-blue-400" : "text-gray-500"}`}>
                                  {track.ext}
                                </span>
                              )}
                            </div>
                          </div>
                          <button
                            onClick={() => setEditing(track as Track)}
                            className="text-xs text-gray-500 hover:text-white px-2 py-1 rounded hover:bg-surface-600 transition-colors shrink-0"
                          >
                            編輯
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {data && (
            <Pagination page={data.page} pages={data.pages} total={data.total} limit={LIMIT} onChange={setPage} />
          )}
        </>
      )}

      {editing && (
        <TagEditor
          track={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            qc.invalidateQueries({ queryKey: ["duplicates"] });
          }}
        />
      )}
    </div>
  );
}
