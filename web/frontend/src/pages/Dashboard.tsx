import { useQuery } from "@tanstack/react-query";
import { getStats } from "../api/client";
import { Music2, Users, Disc3, AlertTriangle, Copy, CheckCircle2, ArrowRightLeft, Edit3, Tag, XCircle } from "lucide-react";
import { useNavigate } from "react-router-dom";

function StatCard({
  label, value, sub, Icon, color, onClick,
}: {
  label: string; value: number | string; sub?: string;
  Icon: React.ElementType; color: string; onClick?: () => void;
}) {
  return (
    <div
      onClick={onClick}
      className={`bg-surface-800 border border-surface-600 rounded-xl p-4 flex items-start gap-3 ${onClick ? "cursor-pointer hover:border-surface-500 transition-colors" : ""}`}
    >
      <div className={`p-2 rounded-lg ${color}`}>
        <Icon size={18} />
      </div>
      <div className="min-w-0">
        <p className="text-2xl font-bold text-white tabular-nums">
          {typeof value === "number" ? value.toLocaleString() : value}
        </p>
        <p className="text-sm text-gray-400">{label}</p>
        {sub && <p className="text-xs text-gray-600 mt-0.5">{sub}</p>}
      </div>
    </div>
  );
}

function StatusBar({ stats }: { stats: Partial<Record<string, number>> }) {
  const total = stats.total || 1;
  const segments = [
    { key: "ok",      color: "bg-green-500",  label: "OK" },
    { key: "rename",  color: "bg-blue-500",   label: "重命名" },
    { key: "move",    color: "bg-yellow-500", label: "移動" },
    { key: "no_tags", color: "bg-red-500",    label: "無標籤" },
    { key: "error",   color: "bg-orange-500", label: "錯誤" },
  ];

  return (
    <div className="bg-surface-800 border border-surface-600 rounded-xl p-4">
      <h3 className="text-sm font-medium text-gray-300 mb-3">掃描狀態分布</h3>
      <div className="flex h-4 rounded-full overflow-hidden mb-3 bg-surface-600 gap-px">
        {segments.map(({ key, color }) => {
          const pct = ((stats[key] ?? 0) / total) * 100;
          return pct > 0 ? (
            <div key={key} className={`${color} transition-all`} style={{ width: `${pct}%` }} title={`${key}: ${stats[key]}`} />
          ) : null;
        })}
      </div>
      <div className="flex flex-wrap gap-3">
        {segments.map(({ key, color, label }) => (
          <div key={key} className="flex items-center gap-1.5 text-xs text-gray-400">
            <div className={`w-2.5 h-2.5 rounded-sm ${color}`} />
            {label}: <span className="text-gray-200 font-medium">{(stats[key] ?? 0).toLocaleString()}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function MissingBar({ label, count, total }: { label: string; count: number; total: number }) {
  const pct = total > 0 ? (count / total) * 100 : 0;
  return (
    <div className="flex items-center gap-3">
      <span className="text-xs text-gray-400 w-20 shrink-0 text-right">{label}</span>
      <div className="flex-1 bg-surface-600 rounded-full h-2">
        <div className="bg-red-500 h-2 rounded-full" style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs text-gray-300 w-16 tabular-nums">{count.toLocaleString()}</span>
    </div>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { data: stats, isLoading, isError } = useQuery({ queryKey: ["stats"], queryFn: getStats });

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64 text-gray-500">
        載入中…
      </div>
    );
  }

  if (isError || !stats) {
    return (
      <div className="flex items-center justify-center h-64 text-red-400">
        無法載入資料。請確認後端伺服器是否正在執行。
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white">儀表板</h2>
        <p className="text-sm text-gray-500 mt-0.5">音樂庫概況</p>
      </div>

      {/* Top cards */}
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
        <StatCard label="總曲目"   value={stats.total}          Icon={Music2}        color="bg-accent/20 text-accent-light"     onClick={() => navigate("/tracks")} />
        <StatCard label="演出者"   value={stats.artists_count}  Icon={Users}         color="bg-blue-900/40 text-blue-400"        onClick={() => navigate("/artists")} />
        <StatCard label="專輯"     value={stats.albums_count}   Icon={Disc3}         color="bg-purple-900/40 text-purple-400"    onClick={() => navigate("/albums")} />
        <StatCard label="正常"     value={stats.ok}             Icon={CheckCircle2}  color="bg-green-900/40 text-green-400" />
        <StatCard label="重複檔案" value={stats.duplicates_count} Icon={Copy}        color="bg-yellow-900/40 text-yellow-400"   onClick={() => navigate("/duplicates")} />
        <StatCard label="需修正"   value={(stats.no_tags ?? 0) + (stats.error ?? 0)} Icon={AlertTriangle} color="bg-red-900/40 text-red-400" onClick={() => navigate("/issues")} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <StatusBar stats={stats as unknown as Partial<Record<string, number>>} />

        {/* Missing metadata */}
        <div className="bg-surface-800 border border-surface-600 rounded-xl p-4">
          <h3 className="text-sm font-medium text-gray-300 mb-4">缺少元資料</h3>
          <div className="space-y-3">
            <MissingBar label="演出者"  count={stats.missing_artist} total={stats.total} />
            <MissingBar label="專輯"    count={stats.missing_album}  total={stats.total} />
            <MissingBar label="標題"    count={stats.missing_title}  total={stats.total} />
            <MissingBar label="曲目號"  count={stats.missing_track}  total={stats.total} />
          </div>
          <button
            onClick={() => navigate("/issues")}
            className="mt-4 w-full text-xs text-accent hover:text-accent-light transition-colors"
          >
            查看所有需要修正的檔案 →
          </button>
        </div>
      </div>

      {/* Quick action cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { icon: Edit3,         label: "需要移動", count: stats.move,    desc: "路徑需要變更",       status: "MOVE",    color: "border-yellow-800/50 hover:border-yellow-700" },
          { icon: Tag,           label: "需要重命名",count: stats.rename, desc: "僅檔名需要調整",     status: "RENAME",  color: "border-blue-800/50 hover:border-blue-700" },
          { icon: XCircle,       label: "無標籤",   count: stats.no_tags, desc: "完全沒有 ID3 標籤", status: "NO_TAGS", color: "border-red-800/50 hover:border-red-700" },
          { icon: ArrowRightLeft,label: "讀取錯誤", count: stats.error,   desc: "標籤讀取失敗",       status: "ERROR",   color: "border-orange-800/50 hover:border-orange-700" },
        ].map(({ icon: Icon, label, count, desc, status, color }) => (
          <button
            key={status}
            onClick={() => navigate(`/tracks?status=${status}`)}
            className={`bg-surface-800 border ${color} rounded-xl p-4 text-left transition-colors`}
          >
            <div className="flex items-center justify-between mb-2">
              <Icon size={16} className="text-gray-400" />
              <span className="text-xl font-bold text-white tabular-nums">{count?.toLocaleString() ?? 0}</span>
            </div>
            <p className="text-sm font-medium text-gray-200">{label}</p>
            <p className="text-xs text-gray-500 mt-0.5">{desc}</p>
          </button>
        ))}
      </div>

      {/* Format breakdown */}
      {stats.extensions && (
        <div className="bg-surface-800 border border-surface-600 rounded-xl p-4">
          <h3 className="text-sm font-medium text-gray-300 mb-3">格式分布</h3>
          <div className="flex gap-4">
            {Object.entries(stats.extensions).map(([ext, count]) => (
              <div key={ext} className="flex items-center gap-2">
                <span className={`text-sm font-mono font-medium ${ext === ".m4a" ? "text-blue-400" : "text-gray-300"}`}>{ext}</span>
                <span className="text-sm text-gray-400">{count.toLocaleString()} 首</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
