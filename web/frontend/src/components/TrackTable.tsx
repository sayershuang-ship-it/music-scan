import { useState } from "react";
import { Pencil, ChevronUp, ChevronDown, ChevronsUpDown } from "lucide-react";
import { Track } from "../api/client";
import StatusBadge from "./StatusBadge";
import TagEditor from "./TagEditor";

interface Props {
  tracks: Track[];
  sortBy?: string;
  sortDir?: string;
  onSort?: (field: string) => void;
  onSaved?: () => void;
  showStatus?: boolean;
}

const columns = [
  { key: "title",     label: "標題",   grow: true },
  { key: "artist",    label: "演出者", grow: true },
  { key: "album",     label: "專輯",   grow: true },
  { key: "track_num", label: "曲目",   grow: false },
  { key: "ext",       label: "格式",   grow: false },
];

function SortIcon({ field, sortBy, sortDir }: { field: string; sortBy?: string; sortDir?: string }) {
  if (sortBy !== field) return <ChevronsUpDown size={13} className="text-gray-600" />;
  return sortDir === "asc" ? (
    <ChevronUp size={13} className="text-accent" />
  ) : (
    <ChevronDown size={13} className="text-accent" />
  );
}

export default function TrackTable({ tracks, sortBy, sortDir, onSort, onSaved, showStatus = true }: Props) {
  const [editing, setEditing] = useState<Track | null>(null);

  if (tracks.length === 0) {
    return (
      <div className="text-center py-12 text-gray-500">
        <p>沒有符合條件的音樂</p>
      </div>
    );
  }

  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-gray-500 border-b border-surface-600">
              {showStatus && <th className="pb-2 pr-3 text-left font-medium w-20">狀態</th>}
              {columns.map((col) => (
                <th
                  key={col.key}
                  className={`pb-2 pr-3 text-left font-medium ${col.grow ? "min-w-[120px]" : "w-16"} ${
                    onSort ? "cursor-pointer hover:text-gray-300 select-none" : ""
                  }`}
                  onClick={() => onSort?.(col.key)}
                >
                  <span className="flex items-center gap-1">
                    {col.label}
                    {onSort && <SortIcon field={col.key} sortBy={sortBy} sortDir={sortDir} />}
                  </span>
                </th>
              ))}
              <th className="pb-2 w-8" />
            </tr>
          </thead>
          <tbody className="divide-y divide-surface-700">
            {tracks.map((track, i) => (
              <tr key={track.path + i} className="table-row-hover group" onClick={() => setEditing(track)}>
                {showStatus && (
                  <td className="py-2 pr-3">
                    <StatusBadge status={track.status} small />
                  </td>
                )}
                <td className="py-2 pr-3 max-w-[200px]">
                  <span className="truncate block text-gray-100">{track.title || <span className="text-gray-500 italic">未知標題</span>}</span>
                  {track.issues.length > 0 && (
                    <span className="text-xs text-orange-400">
                      {track.issues.map((i) => issueLabelMap[i] ?? i).join(", ")}
                    </span>
                  )}
                </td>
                <td className="py-2 pr-3 max-w-[160px]">
                  <span className="truncate block text-gray-300">{track.artist || <span className="text-gray-500 italic">—</span>}</span>
                </td>
                <td className="py-2 pr-3 max-w-[160px]">
                  <span className="truncate block text-gray-300">{track.album || <span className="text-gray-500 italic">—</span>}</span>
                </td>
                <td className="py-2 pr-3 text-gray-400">{track.track_num || "—"}</td>
                <td className="py-2 pr-3">
                  <span className={`text-xs font-mono ${track.ext === ".m4a" ? "text-blue-400" : "text-gray-400"}`}>
                    {track.ext || "—"}
                  </span>
                </td>
                <td className="py-2">
                  <button
                    onClick={(e) => { e.stopPropagation(); setEditing(track); }}
                    className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-surface-500 text-gray-400 hover:text-white transition-all"
                    title="編輯標籤"
                  >
                    <Pencil size={13} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editing && (
        <TagEditor
          track={editing}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); onSaved?.(); }}
        />
      )}
    </>
  );
}

const issueLabelMap: Record<string, string> = {
  no_tags:        "無標籤",
  error:          "讀取錯誤",
  missing_artist: "缺演出者",
  missing_album:  "缺專輯",
  missing_title:  "缺標題",
  missing_track:  "缺曲目號",
};
