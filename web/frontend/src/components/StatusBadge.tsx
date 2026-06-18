interface Props {
  status: string;
  small?: boolean;
}

const cfg: Record<string, { label: string; cls: string }> = {
  OK:      { label: "OK",      cls: "bg-green-900/60 text-green-300 border-green-700/50" },
  RENAME:  { label: "重命名",  cls: "bg-blue-900/60 text-blue-300 border-blue-700/50" },
  MOVE:    { label: "移動",    cls: "bg-yellow-900/60 text-yellow-300 border-yellow-700/50" },
  NO_TAGS: { label: "無標籤",  cls: "bg-red-900/60 text-red-300 border-red-700/50" },
  ERROR:   { label: "錯誤",    cls: "bg-orange-900/60 text-orange-300 border-orange-700/50" },
};

export default function StatusBadge({ status, small }: Props) {
  const { label, cls } = cfg[status] ?? { label: status, cls: "bg-gray-700 text-gray-300 border-gray-600" };
  const size = small ? "px-1.5 py-0.5 text-[10px]" : "px-2 py-1 text-xs";
  return (
    <span className={`inline-block rounded border font-medium ${size} ${cls}`}>{label}</span>
  );
}
