import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, Link } from "react-router-dom";
import { ArrowLeft, ChevronDown, ChevronRight, Music2 } from "lucide-react";
import { getArtist } from "../api/client";
import TrackTable from "../components/TrackTable";

export default function ArtistDetail() {
  const { name } = useParams<{ name: string }>();
  const qc = useQueryClient();
  const [expandedAlbums, setExpandedAlbums] = useState<Set<string>>(new Set());

  const { data, isLoading, isError } = useQuery({
    queryKey: ["artist", name],
    queryFn: () => getArtist(decodeURIComponent(name ?? "")),
    enabled: !!name,
  });

  const toggleAlbum = (album: string) =>
    setExpandedAlbums((prev) => {
      const next = new Set(prev);
      next.has(album) ? next.delete(album) : next.add(album);
      return next;
    });

  const expandAll = () => setExpandedAlbums(new Set(data?.albums.map((a) => a.album) ?? []));
  const collapseAll = () => setExpandedAlbums(new Set());

  if (isLoading) {
    return <div className="flex items-center justify-center h-64 text-gray-500 p-6">載入中…</div>;
  }

  if (isError || !data) {
    return (
      <div className="p-6">
        <Link to="/artists" className="flex items-center gap-1.5 text-sm text-gray-400 hover:text-white mb-4">
          <ArrowLeft size={14} /> 返回演出者列表
        </Link>
        <p className="text-red-400">找不到此演出者</p>
      </div>
    );
  }

  return (
    <div className="p-6">
      <Link to="/artists" className="flex items-center gap-1.5 text-sm text-gray-400 hover:text-white mb-6">
        <ArrowLeft size={14} /> 返回演出者列表
      </Link>

      {/* Artist header */}
      <div className="flex items-start gap-4 mb-6">
        <div className="w-16 h-16 bg-surface-700 rounded-full flex items-center justify-center text-2xl shrink-0">
          {data.artist[0]?.toUpperCase() ?? "?"}
        </div>
        <div>
          <h2 className="text-2xl font-bold text-white">{data.artist}</h2>
          <p className="text-gray-400 mt-1">
            {data.album_count} 張專輯 · {data.track_count} 首曲目
          </p>
          <div className="flex gap-2 mt-2">
            <button onClick={expandAll} className="text-xs text-gray-500 hover:text-white">全部展開</button>
            <span className="text-gray-600">·</span>
            <button onClick={collapseAll} className="text-xs text-gray-500 hover:text-white">全部收起</button>
          </div>
        </div>
      </div>

      {/* Albums */}
      <div className="space-y-2">
        {data.albums.map((album) => {
          const isExpanded = expandedAlbums.has(album.album);
          return (
            <div key={album.album} className="bg-surface-800 border border-surface-600 rounded-xl overflow-hidden">
              <button
                className="w-full flex items-center gap-3 p-4 hover:bg-surface-700 transition-colors text-left"
                onClick={() => toggleAlbum(album.album)}
              >
                <div className="w-10 h-10 bg-surface-600 rounded-lg flex items-center justify-center shrink-0">
                  <Music2 size={16} className="text-gray-400" />
                </div>
                <div className="flex-1 min-w-0">
                  <p className="font-medium text-white truncate">{album.album}</p>
                  <p className="text-xs text-gray-500">{album.track_count} 首曲目</p>
                </div>
                {isExpanded ? (
                  <ChevronDown size={16} className="text-gray-400 shrink-0" />
                ) : (
                  <ChevronRight size={16} className="text-gray-400 shrink-0" />
                )}
              </button>

              {isExpanded && (
                <div className="border-t border-surface-600 p-4">
                  <TrackTable
                    tracks={album.tracks}
                    showStatus
                    onSaved={() => {
                      qc.invalidateQueries({ queryKey: ["artist", name] });
                    }}
                  />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
