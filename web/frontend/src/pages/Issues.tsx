import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Tag, Users, Disc3, Hash, FileX, AlertOctagon } from "lucide-react";
import { getIssues } from "../api/client";
import TrackTable from "../components/TrackTable";

const TABS = [
  { key: "no_tags",        label: "無標籤",    Icon: Tag,          desc: "完全沒有 ID3/MP4 標籤的檔案，需要手動補充所有資訊" },
  { key: "errors",         label: "讀取錯誤",  Icon: AlertOctagon, desc: "標籤讀取過程中發生錯誤的檔案" },
  { key: "missing_artist", label: "缺演出者",  Icon: Users,        desc: "標籤中沒有演出者資訊" },
  { key: "missing_album",  label: "缺專輯",    Icon: Disc3,        desc: "標籤中沒有專輯資訊" },
  { key: "missing_title",  label: "缺標題",    Icon: FileX,        desc: "標籤中沒有歌曲標題" },
  { key: "missing_track",  label: "缺曲目號",  Icon: Hash,         desc: "標籤中沒有曲目編號" },
];

export default function Issues() {
  const qc = useQueryClient();
  const [activeTab, setActiveTab] = useState("no_tags");

  const { data, isLoading } = useQuery({
    queryKey: ["issues"],
    queryFn: getIssues,
  });

  const total = data ? Object.values(data).reduce((acc, v) => acc + v.count, 0) : 0;
  const activeData = data?.[activeTab];
  const activeTab_ = TABS.find((t) => t.key === activeTab);

  return (
    <div className="p-6">
      <div className="mb-6">
        <h2 className="text-xl font-bold text-white flex items-center gap-2">
          <AlertTriangle size={20} className="text-yellow-400" />
          待修正項目
        </h2>
        <p className="text-sm text-gray-500 mt-0.5">
          共 {isLoading ? "…" : total.toLocaleString()} 筆需要人工修正的標籤
        </p>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 mb-6">
        {TABS.map(({ key, label, Icon }) => {
          const count = data?.[key]?.count ?? 0;
          const isActive = activeTab === key;
          return (
            <button
              key={key}
              onClick={() => setActiveTab(key)}
              className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm border transition-colors ${
                isActive
                  ? "bg-accent/20 border-accent/50 text-accent-light"
                  : "border-surface-600 text-gray-400 hover:text-white hover:border-surface-500"
              }`}
            >
              <Icon size={14} />
              {label}
              <span className={`ml-1 text-xs px-1.5 py-0.5 rounded-full ${
                count > 0
                  ? isActive ? "bg-accent/40 text-white" : "bg-red-900/60 text-red-300"
                  : "bg-surface-600 text-gray-500"
              }`}>
                {isLoading ? "…" : count}
              </span>
            </button>
          );
        })}
      </div>

      {/* Content */}
      <div className="bg-surface-800 border border-surface-600 rounded-xl p-4">
        {activeTab_ && (
          <div className="mb-4">
            <p className="text-sm text-gray-400 flex items-center gap-2">
              <activeTab_.Icon size={14} />
              {activeTab_.desc}
            </p>
            {activeData && activeData.count > 100 && (
              <p className="text-xs text-yellow-500 mt-1">
                ⚠ 顯示前 100 筆（共 {activeData.count} 筆）
              </p>
            )}
          </div>
        )}

        {isLoading ? (
          <div className="flex items-center justify-center py-12 text-gray-500">載入中…</div>
        ) : !activeData || activeData.count === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 text-gray-500">
            <span className="text-3xl mb-2">✓</span>
            <p>這個類別沒有問題！</p>
          </div>
        ) : (
          <TrackTable
            tracks={activeData.tracks}
            showStatus
            onSaved={() => {
              qc.invalidateQueries({ queryKey: ["issues"] });
              qc.invalidateQueries({ queryKey: ["stats"] });
            }}
          />
        )}
      </div>
    </div>
  );
}
