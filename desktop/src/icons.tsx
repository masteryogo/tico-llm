import { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement> & { size?: number };

function BaseIcon({ size = 15, children, ...rest }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
      style={{ flexShrink: 0 }}
      {...rest}
    >
      {children}
    </svg>
  );
}

export function ChatIcon(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path
        d="M2.5 3.75A1.25 1.25 0 0 1 3.75 2.5h8.5a1.25 1.25 0 0 1 1.25 1.25v6a1.25 1.25 0 0 1-1.25 1.25H6.2l-2.95 2.4v-2.4H3.75A1.25 1.25 0 0 1 2.5 9.75v-6Z"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function CpuIcon(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <rect
        x="4"
        y="4"
        width="8"
        height="8"
        rx="1.6"
        stroke="currentColor"
        strokeWidth="1.35"
      />
      <rect
        x="6.3"
        y="6.3"
        width="3.4"
        height="3.4"
        rx="0.6"
        stroke="currentColor"
        strokeWidth="1.2"
      />
      <path
        d="M6 1.8v2.2M10 1.8v2.2M6 12v2.2M10 12v2.2M1.8 6H4M1.8 10H4M12 6h2.2M12 10h2.2"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function DocsIcon(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path
        d="M4 2.25h5.6L12.75 5.4v8.1a.75.75 0 0 1-.75.75H4a.75.75 0 0 1-.75-.75V3A.75.75 0 0 1 4 2.25Z"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      <path
        d="M9.5 2.4v3.1h3.1M5.5 8.2h5M5.5 10.7h3.6"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function ProvidersIcon(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <circle cx="4" cy="4.2" r="1.75" stroke="currentColor" strokeWidth="1.35" />
      <circle cx="4" cy="11.8" r="1.75" stroke="currentColor" strokeWidth="1.35" />
      <circle cx="12.2" cy="8" r="1.95" stroke="currentColor" strokeWidth="1.35" />
      <path
        d="M5.65 4.9 10.4 7.15M5.65 11.1l4.75-2.25"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function OfflineIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M8 2.1 3.2 4.1v3.7c0 3.05 2.04 5.38 4.8 6.2 2.76-.82 4.8-3.15 4.8-6.2V4.1L8 2.1Z"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      <path
        d="m6.1 8.05 1.3 1.3 2.55-2.6"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function AutoRouteIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M2.25 5.25h4.1l3.3 5.5h4.1M11.6 3.5l2.15 1.75L11.6 7M11.6 9l2.15 1.75-2.15 1.75M2.25 10.75h3.1"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function CloudIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M5.1 12.25h6.3a2.6 2.6 0 0 0 .35-5.18A3.75 3.75 0 0 0 4.5 6.1a2.85 2.85 0 0 0 .6 6.15Z"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function BookSearchIcon(props: IconProps) {
  return (
    <BaseIcon size={14} {...props}>
      <path
        d="M3.25 2.75h6.5a1 1 0 0 1 1 1v2.5M3.25 2.75v10.5h4.5"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="10.4" cy="10.4" r="2.2" stroke="currentColor" strokeWidth="1.35" />
      <path
        d="m12.1 12.1 1.65 1.65"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function PlusIcon(props: IconProps) {
  return (
    <BaseIcon size={13} {...props}>
      <path
        d="M8 3.25v9.5M3.25 8h9.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function TrashIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M3.5 4.5h9M6 4.5V3a.5.5 0 0 1 .5-.5h3a.5.5 0 0 1 .5.5v1.5m-5 0 .5 8.5a.5.5 0 0 0 .5.5h4a.5.5 0 0 0 .5-.5l.5-8.5"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function SunIcon(props: IconProps) {
  return (
    <BaseIcon size={14} {...props}>
      <circle cx="8" cy="8" r="3" stroke="currentColor" strokeWidth="1.35" />
      <path
        d="M8 1.75v1.5M8 12.75v1.5M1.75 8h1.5M12.75 8h1.5M3.58 3.58l1.06 1.06M11.36 11.36l1.06 1.06M12.42 3.58l-1.06 1.06M4.64 11.36l-1.06 1.06"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function MoonIcon(props: IconProps) {
  return (
    <BaseIcon size={14} {...props}>
      <path
        d="M13.2 10.1A5.5 5.5 0 0 1 5.9 2.8a5.5 5.5 0 1 0 7.3 7.3Z"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function GlobeIcon(props: IconProps) {
  return (
    <BaseIcon size={13} {...props}>
      <circle cx="8" cy="8" r="5.75" stroke="currentColor" strokeWidth="1.3" />
      <path
        d="M2.5 8h11M8 2.25c1.6 1.6 2.4 3.5 2.4 5.75S9.6 12.15 8 13.75c-1.6-1.6-2.4-3.5-2.4-5.75S6.4 3.85 8 2.25Z"
        stroke="currentColor"
        strokeWidth="1.25"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function GaugeIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M3.1 11.8a5.75 5.75 0 1 1 9.8 0"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
      <path
        d="M8 8.5 10.8 5.7"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      <circle cx="8" cy="8.7" r="1" fill="currentColor" />
    </BaseIcon>
  );
}

export function PlayIcon(props: IconProps) {
  return (
    <BaseIcon size={13} {...props}>
      <path
        d="M5 3.6 12.2 8 5 12.4V3.6Z"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function DownloadIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M8 2.5v7.2m0 0-2.7-2.7M8 9.7l2.7-2.7M3 12.8h10"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function PowerOffIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M8 2.25v4.5M5.1 4.1a5 5 0 1 0 5.8 0"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function SendIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M2.4 7.7 13.4 2.8l-3.1 10.6-2.5-3.8-5.4-1.9Zm5.4 1.9 5.6-6.8"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

/* The mark fills its viewBox, unlike the stroked icons around it: it is read as
   a shape, not a glyph, so its drawn size is its rendered size. */
export function StopIcon(props: IconProps) {
  return (
    <BaseIcon size={13} {...props}>
      <rect x="1.5" y="1.5" width="13" height="13" rx="3" fill="currentColor" />
    </BaseIcon>
  );
}

export function CopyIcon(props: IconProps) {
  return (
    <BaseIcon size={12.5} {...props}>
      <rect
        x="5.5"
        y="5.5"
        width="7.5"
        height="7.5"
        rx="1.5"
        stroke="currentColor"
        strokeWidth="1.3"
      />
      <path
        d="M3.5 10.5H3A1.5 1.5 0 0 1 1.5 9V3A1.5 1.5 0 0 1 3 1.5h6A1.5 1.5 0 0 1 10.5 3v.5"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function CheckIcon(props: IconProps) {
  return (
    <BaseIcon size={12.5} {...props}>
      <path
        d="m3.2 8.3 3.1 3.1 6.5-6.6"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function FolderPlusIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M2.25 4.25A1.25 1.25 0 0 1 3.5 3h3l1.4 1.6h4.6a1.25 1.25 0 0 1 1.25 1.25v6.4a1.25 1.25 0 0 1-1.25 1.25h-9a1.25 1.25 0 0 1-1.25-1.25v-8Z"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      <path
        d="M8 7.2v3.6M6.2 9h3.6"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function SearchIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <circle cx="7.2" cy="7.2" r="4.3" stroke="currentColor" strokeWidth="1.4" />
      <path
        d="m10.4 10.4 3.1 3.1"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function NotePlusIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <rect
        x="2.75"
        y="2.25"
        width="10.5"
        height="11.5"
        rx="1.7"
        stroke="currentColor"
        strokeWidth="1.35"
      />
      <path
        d="M8 5.8v4.4M5.8 8h4.4"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function KeyIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <circle cx="5.5" cy="8.5" r="2.8" stroke="currentColor" strokeWidth="1.35" />
      <path
        d="M7.8 6.8 13.2 3.5m-1.4.85 1.3 1.55m-2.8-.65 1.2 1.4"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

export function RefreshIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M13 8a5 5 0 1 1-1.45-3.53L13 5.8M13 2.8v3h-3"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function PromptSparkIcon(props: IconProps) {
  return (
    <BaseIcon size={13.5} {...props}>
      <path
        d="M8 2.4 9.35 6.65 13.6 8 9.35 9.35 8 13.6 6.65 9.35 2.4 8l4.25-1.35L8 2.4Z"
        stroke="currentColor"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

export function PanelLeftIcon(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <rect
        x="2.5"
        y="2.5"
        width="11"
        height="11"
        rx="2"
        stroke="currentColor"
        strokeWidth="1.35"
      />
      <path d="M6.4 2.5v11" stroke="currentColor" strokeWidth="1.35" />
    </BaseIcon>
  );
}

/** The affordance that says a control opens a menu rather than acting. */
export function ChevronIcon(props: IconProps) {
  return (
    <BaseIcon size={12} {...props}>
      <path
        d="M4 6.2 8 10.2 12 6.2"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </BaseIcon>
  );
}

/** Dismissal, for a dialog that must be closable without reading a word. */
export function CloseIcon(props: IconProps) {
  return (
    <BaseIcon size={14} {...props}>
      <path
        d="M4.2 4.2 11.8 11.8M11.8 4.2 4.2 11.8"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </BaseIcon>
  );
}

/** The brand mark: a cross with a square cut out of its centre.
 *
 * Not a BaseIcon, because the mark is 76x48 and BaseIcon is square. It was a
 * PNG until the accent became two colours - `#0f766e` on light, `#2dd4bf` on
 * dark, opposite ends of lightness so each one contrasts with its own canvas.
 * A fixed-colour file can only ever be one of them, so it was always wrong on
 * one theme. `currentColor` lets the mark follow whatever the stylesheet says.
 *
 * The outline is one path rather than two overlapping rectangles: with
 * `evenodd`, an overlap cancels itself and the mark would be drawn hollow
 * where its arms cross. Corners are square - the radius of the app icon is
 * 1.5 of these 76 units, which at the 22px this renders at is under half a
 * pixel.
 */
export function TicoMark(props: SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 76 48"
      fill="currentColor"
      aria-hidden="true"
      style={{ flexShrink: 0 }}
      {...props}
    >
      <path
        fillRule="evenodd"
        d="M15 0h46v8h15v32H61v8H15v-8H0V8h15z M31 17h14v14H31z"
      />
    </svg>
  );
}

export function MoreIcon(props: IconProps) {
  return (
    <BaseIcon size={15} {...props}>
      <circle cx="3.5" cy="8" r="1.25" fill="currentColor" />
      <circle cx="8" cy="8" r="1.25" fill="currentColor" />
      <circle cx="12.5" cy="8" r="1.25" fill="currentColor" />
    </BaseIcon>
  );
}
