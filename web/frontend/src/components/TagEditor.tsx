import { useState, useEffect } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { X, Save, RefreshCw, AlertCircle } from "lucide-react";
import { getTrackTags, updateTrackTags, TagData, Track } from "../api/client";

interface Props {
  track: Track;
  onClose: () => void;
  onSaved: () => void;
}

const FIELDS: { key: keyof TagData; label: string; placeholder: string }[] = [
  { key: "title",       label: "標題",    placeholder: "歌曲標題" },
  { key: "artist",      label: "演出者",  placeholder: "演出者名稱" },
  { key: "albumartist", label: "專輯藝術家", placeholder: "專輯主要藝術家" },
  { key: "album",       label: "專輯",    placeholder: "專輯名稱" },
  { key: "track_number",label: "曲目編號", placeholder: "例：5 或 5/12" },
  { key: "disc_number", label: "碟片編號", placeholder: "例：1 或 1/2" },
];

export default function TagEditor({ track, onClose, onSaved }: Props) {
  const [form, setForm] = useState<Partial<TagData>>({});
  const [saved, setSaved] = useState(false);

  const { data: tags, isLoading, isError, error } = useQuery({
    queryKey: ["tags", track.path],
    queryFn: () => getTrackTags(track.path),
    retry: false,
  });

  useEffect(() => {
    if (tags) setForm(tags);
  }, [tags]);

  const mutation = useMutation({
    mutationFn: (data: Partial<TagData>) => updateTrackTags(track.path, data),
    onSuccess: () => {
      setSaved(true);
      setTimeout(() => {
        setSaved(false);
        onSaved();
        onClose();
      }, 800);
    },
  });

  const handleSave = () => {
    if (!tags) return;
    const changed: Partial<TagData> = {};
    (Object.keys(form) as (keyof TagData)[]).forEach((k) => {
      if (form[k] !== tags[k]) changed[k] = form[k];
    });
    if (Object.keys(changed).length === 0) {
      onClose();
      return;
    }
    mutation.mutate(changed);
  };

  const filename = track.path.split("/").pop() ?? track.path;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm">
      <div className="bg-surface-800 border border-surface-600 rounded-xl w-full max-w-lg shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-surface-600">
          <div className="min-w-0">
            <h2 className="font-semibold text-white truncate">編輯標籤</h2>
            <p className="text-xs text-gray-400 truncate mt-0.5">{filename}</p>
          </div>
          <button onClick={onClose} className="p-1.5 hover:bg-surface-600 rounded text-gray-400 hover:text-white ml-3">
            <X size={18} />
          </button>
        </div>

        {/* Body */}
        <div className="p-4">
          {isLoading && (
            <div className="flex items-center justify-center py-10 text-gray-400">
              <RefreshCw size={20} className="animate-spin mr-2" />
              讀取標籤中…
            </div>
          )}

          {isError && (
            <div className="flex items-center gap-2 text-orange-400 bg-orange-900/20 rounded p-3 text-sm">
              <AlertCircle size={16} />
              <span>
                無法讀取檔案標籤（檔案可能不在此機器上）。
                您仍可在下方輸入要儲存的資料。
              </span>
            </div>
          )}

          {(!isLoading) && (
            <div className="space-y-3 mt-2">
              {FIELDS.map(({ key, label, placeholder }) => (
                <div key={key}>
                  <label className="block text-xs font-medium text-gray-400 mb-1">{label}</label>
                  <input
                    className="w-full bg-surface-700 border border-surface-500 rounded px-3 py-2 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent"
                    placeholder={placeholder}
                    value={form[key] ?? ""}
                    onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
                  />
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between p-4 border-t border-surface-600">
          <span className="text-xs text-gray-500">{track.path}</span>
          <div className="flex gap-2 ml-3">
            <button
              onClick={onClose}
              className="px-3 py-1.5 text-sm rounded bg-surface-600 hover:bg-surface-500 text-gray-300 transition-colors"
            >
              取消
            </button>
            <button
              onClick={handleSave}
              disabled={mutation.isPending || isLoading}
              className={`px-4 py-1.5 text-sm rounded font-medium flex items-center gap-1.5 transition-all ${
                saved
                  ? "bg-green-600 text-white"
                  : "bg-accent hover:bg-accent-dark text-white disabled:opacity-50"
              }`}
            >
              <Save size={14} />
              {mutation.isPending ? "儲存中…" : saved ? "已儲存！" : "儲存"}
            </button>
          </div>
        </div>

        {mutation.isError && (
          <p className="px-4 pb-3 text-xs text-red-400">
            儲存失敗：{(mutation.error as Error)?.message}
          </p>
        )}
      </div>
    </div>
  );
}
