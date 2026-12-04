// Shared Tailwind recipes. Full class names keep automatic source detection reliable.
export const card = 'rounded-lg border border-line bg-white shadow-none motion-safe:animate-page-reveal';
export const eyebrow = 'text-[11px] font-semibold leading-relaxed text-muted';
export const primaryButton = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-brand px-3 py-2 text-xs font-semibold text-white transition hover:bg-brand-dark disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-muted motion-reduce:transition-none';
export const secondaryButton = 'inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-lg border border-control bg-white px-2.5 py-2 text-xs font-semibold text-brand transition hover:border-brand hover:bg-blue-50 disabled:cursor-not-allowed disabled:border-control disabled:bg-slate-100 disabled:text-muted motion-reduce:transition-none';
export const dangerButton = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border border-red-700 bg-red-50 px-3 py-2 text-xs font-semibold text-red-800 hover:bg-red-100 disabled:cursor-not-allowed disabled:border-control disabled:bg-slate-100 disabled:text-muted';
export const iconButton = 'grid size-11 shrink-0 place-items-center rounded-lg border border-control bg-white text-xl text-brand transition hover:bg-blue-50 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-muted';
export const textButton = 'inline-flex min-h-11 items-center justify-center gap-2 bg-transparent px-2 py-1.5 text-xs font-semibold text-brand hover:bg-blue-50 disabled:cursor-not-allowed disabled:text-muted';
export const countPill = 'inline-grid h-6 min-w-6 place-items-center rounded bg-slate-100 px-1.5 text-[11px] font-semibold tabular-nums text-muted';
export const routeStage = 'flex min-h-0 flex-1 flex-col gap-2 motion-safe:animate-page-reveal';
export const field = 'min-h-11 min-w-0 rounded-lg border border-control bg-white px-3 py-2 text-sm text-ink placeholder:text-muted focus:border-brand';
export const checkbox = 'size-4 shrink-0 cursor-pointer accent-brand';
export const navbarItem = 'flex min-h-11 w-full items-center justify-center gap-2 rounded-xl px-3 py-1.5 transition-colors duration-200 motion-reduce:transition-none max-[800px]:gap-1.5 max-[800px]:px-2 max-[650px]:gap-1 max-[650px]:rounded-lg max-[650px]:px-1';
export const presentBadge = 'inline-flex items-center gap-1 rounded-full bg-success-soft px-2 py-1 text-[11px] font-semibold text-success';
export const absentBadge = 'inline-flex items-center gap-1 rounded-full bg-danger-soft px-2 py-1 text-[11px] font-semibold text-danger';
export const segmentedTabs = 'hidden h-11 shrink-0 gap-1 rounded-lg bg-slate-100 max-[800px]:flex [&>button]:min-w-0 [&>button]:flex-1 [&>button]:rounded-md [&>button]:border [&>button]:border-transparent [&>button]:px-2 [&>button]:text-xs [&>button]:font-semibold [&>button]:text-muted [&>button[aria-pressed=true]]:border-brand [&>button[aria-pressed=true]]:bg-white [&>button[aria-pressed=true]]:text-brand [&>button[aria-pressed=true]]:shadow-sm';

const localMeterTones: Record<string, readonly string[]> = {
  colors: ['bg-yellow-200', 'bg-teal-200', 'bg-orange-200', 'bg-slate-300', 'bg-red-200'],
  thermometer: ['bg-blue-100', 'bg-cyan-100', 'bg-yellow-100', 'bg-orange-200', 'bg-red-200'],
  emoji: ['bg-yellow-100', 'bg-teal-100', 'bg-blue-100', 'bg-slate-100', 'bg-rose-100'],
  volume: ['bg-slate-100', 'bg-blue-100', 'bg-blue-200', 'bg-orange-200'],
  weather: ['bg-yellow-100', 'bg-slate-100', 'bg-blue-100', 'bg-violet-100', 'bg-slate-200'],
  battery: ['bg-red-100', 'bg-orange-100', 'bg-blue-100', 'bg-green-100'],
  drinks: ['bg-orange-100', 'bg-sky-100', 'bg-green-100', 'bg-cyan-100', 'bg-slate-100'],
  expressions: ['bg-orange-100', 'bg-yellow-100', 'bg-violet-100', 'bg-green-100', 'bg-rose-100'],
  soundtrack: ['bg-violet-100', 'bg-pink-100', 'bg-blue-100', 'bg-orange-100', 'bg-slate-200'],
  traffic: ['bg-green-100', 'bg-yellow-100', 'bg-red-100'],
  plate: ['bg-cyan-100', 'bg-green-100', 'bg-orange-100', 'bg-red-100'],
  mindset: ['bg-blue-100', 'bg-orange-100', 'bg-cyan-100', 'bg-slate-200'],
  rose: ['bg-rose-100', 'bg-amber-100', 'bg-green-100'],
};
export const localMeterTone = (meterId: string, choice: number) => localMeterTones[meterId]?.[choice] ?? 'bg-slate-100';

const localMeterMotions: Record<string, string> = {
  colors: 'motion-safe:animate-activity-spin',
  thermometer: 'motion-safe:animate-activity-rise',
  emoji: 'motion-safe:animate-activity-bounce',
  volume: 'motion-safe:animate-activity-beat',
  weather: 'motion-safe:animate-activity-float',
  battery: 'motion-safe:animate-activity-beat',
  drinks: 'motion-safe:animate-activity-rise',
  expressions: 'motion-safe:animate-activity-sway',
  soundtrack: 'motion-safe:animate-activity-bounce',
  traffic: 'motion-safe:animate-activity-beat',
  plate: 'motion-safe:animate-activity-sway',
  mindset: 'motion-safe:animate-activity-spin',
  rose: 'motion-safe:animate-activity-float',
};
export const localMeterMotion = (meterId: string) => localMeterMotions[meterId] ?? '';