import axios from "axios";

export const api = axios.create({ baseURL: "/api" });

export interface Track {
  path: string;
  target_path: string;
  status: "OK" | "RENAME" | "MOVE" | "NO_TAGS" | "ERROR";
  artist: string;
  album: string;
  title: string;
  track_num: string;
  ext: string;
  reason: string;
  issues: string[];
}

export interface Artist {
  name: string;
  track_count: number;
  album_count: number;
}

export interface Album {
  artist: string;
  album: string;
  track_count: number;
}

export interface Stats {
  total: number;
  ok: number;
  rename: number;
  move: number;
  no_tags: number;
  error: number;
  missing_artist: number;
  missing_album: number;
  missing_track: number;
  missing_title: number;
  artists_count: number;
  albums_count: number;
  duplicates_count: number;
  extensions?: Record<string, number>;
}

export interface TagData {
  title: string;
  artist: string;
  albumartist: string;
  album: string;
  track_number: string;
  disc_number: string;
}

export interface DuplicateGroup {
  key: string;
  artist: string;
  album: string;
  title: string;
  tracks: Track[];
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  pages: number;
}

// ---- Stats ----
export const getStats = () => api.get<Stats>("/stats").then((r) => r.data);

// ---- Tracks ----
export interface TrackQuery {
  q?: string;
  status?: string;
  artist?: string;
  album?: string;
  issue?: string;
  page?: number;
  limit?: number;
  sort_by?: string;
  sort_dir?: string;
}

export const getTracks = (params: TrackQuery) =>
  api
    .get<{ tracks: Track[]; total: number; page: number; pages: number }>("/tracks", { params })
    .then((r) => r.data);

// ---- Tags ----
export const getTrackTags = (path: string) =>
  api.get<TagData>("/tracks/tags", { params: { path } }).then((r) => r.data);

export const updateTrackTags = (path: string, data: Partial<TagData>) =>
  api.patch<{ success: boolean }>("/tracks/tags", data, { params: { path } }).then((r) => r.data);

// ---- Artists ----
export interface ArtistQuery {
  q?: string;
  page?: number;
  limit?: number;
  sort_by?: string;
  sort_dir?: string;
}

export const getArtists = (params: ArtistQuery) =>
  api
    .get<{ artists: Artist[]; total: number; page: number; pages: number }>("/artists", { params })
    .then((r) => r.data);

export const getArtist = (name: string) =>
  api
    .get<{ artist: string; track_count: number; album_count: number; albums: { album: string; track_count: number; tracks: Track[] }[] }>(`/artists/${encodeURIComponent(name)}`)
    .then((r) => r.data);

// ---- Albums ----
export interface AlbumQuery {
  q?: string;
  artist?: string;
  page?: number;
  limit?: number;
  sort_by?: string;
  sort_dir?: string;
}

export const getAlbums = (params: AlbumQuery) =>
  api
    .get<{ albums: Album[]; total: number; page: number; pages: number }>("/albums", { params })
    .then((r) => r.data);

// ---- Duplicates ----
export const getDuplicates = (page?: number, limit?: number) =>
  api
    .get<{ groups: DuplicateGroup[]; total: number; page: number; pages: number }>("/duplicates", {
      params: { page, limit },
    })
    .then((r) => r.data);

// ---- Issues ----
export const getIssues = () =>
  api
    .get<Record<string, { count: number; tracks: Track[] }>>("/issues")
    .then((r) => r.data);

// ---- Reload ----
export const reloadData = () =>
  api.post<{ success: boolean; total: number }>("/reload").then((r) => r.data);
