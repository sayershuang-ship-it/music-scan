import { NavLink, useNavigate } from "react-router-dom";
import {
  LayoutDashboard, Music2, Users, Disc3,
  AlertTriangle, Copy, RefreshCw
} from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { reloadData } from "../api/client";

const navItems = [
  { to: "/",           label: "儀表板",  Icon: LayoutDashboard },
  { to: "/tracks",     label: "音樂庫",  Icon: Music2 },
  { to: "/artists",    label: "演出者",  Icon: Users },
  { to: "/albums",     label: "專輯",    Icon: Disc3 },
  { to: "/issues",     label: "待修正",  Icon: AlertTriangle },
  { to: "/duplicates", label: "重複檔案",Icon: Copy },
];

export default function Layout({ children }: { children: React.ReactNode }) {
  const navigate = useNavigate();
  const reload = useMutation({
    mutationFn: reloadData,
    onSuccess: () => navigate(0),
  });

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Sidebar */}
      <aside className="w-52 bg-surface-800 border-r border-surface-600 flex flex-col shrink-0">
        <div className="p-4 border-b border-surface-600">
          <div className="flex items-center gap-2">
            <span className="text-2xl">🎵</span>
            <div>
              <h1 className="font-bold text-white text-sm leading-tight">Music Scan</h1>
              <p className="text-xs text-gray-500">音樂庫管理</p>
            </div>
          </div>
        </div>

        <nav className="flex-1 p-2 space-y-0.5">
          {navItems.map(({ to, label, Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors ${
                  isActive
                    ? "bg-accent/20 text-accent-light font-medium"
                    : "text-gray-400 hover:text-white hover:bg-surface-700"
                }`
              }
            >
              <Icon size={16} />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t border-surface-600">
          <button
            onClick={() => reload.mutate()}
            disabled={reload.isPending}
            className="w-full flex items-center justify-center gap-1.5 py-2 text-xs text-gray-400 hover:text-white rounded-lg hover:bg-surface-700 transition-colors disabled:opacity-50"
          >
            <RefreshCw size={13} className={reload.isPending ? "animate-spin" : ""} />
            {reload.isPending ? "重新載入中…" : "重新載入資料"}
          </button>
        </div>
      </aside>

      {/* Main */}
      <main className="flex-1 overflow-y-auto bg-surface-900">
        {children}
      </main>
    </div>
  );
}
