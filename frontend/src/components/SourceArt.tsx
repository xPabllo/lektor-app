import { useId } from "react";
import "./SourceArt.css";

const sheet =
  "M38 9H64Q66.7 9 68.6 10.9L81.1 23.4Q83 25.3 83 28V68Q83 77 74 77H38Q29 77 29 68V18Q29 9 38 9Z";
const fold =
  "M64 9Q66.7 9 68.6 10.9L81.1 23.4Q83 25.3 83 28L71.5 27.1Q65 26.6 64.7 20Z";

export function SourceArt({ video = false }: { video?: boolean }) {
  const id = useId();
  const paint = (name: string) => `url(#${id}-${name})`;
  return (
    <svg
      className="source-art"
      viewBox="0 0 106 88"
      width="106"
      height="88"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <linearGradient id={`${id}-silver`} x2=".28" y2="1">
          <stop stopColor="#f4f4f2" />
          <stop offset=".5" stopColor="#d5d6d9" />
          <stop offset="1" stopColor="#a5a6ac" />
        </linearGradient>
        <linearGradient id={`${id}-ivory`} x2=".3" y2="1">
          <stop stopColor="#fffefb" />
          <stop offset=".45" stopColor="#f7f5f0" />
          <stop offset="1" stopColor="#d9d4cf" />
        </linearGradient>
        <linearGradient id={`${id}-orange`} x1=".26" y1="0" x2=".56" y2="1">
          <stop stopColor="#ffae49" />
          <stop offset=".23" stopColor="#ff882f" />
          <stop offset=".58" stopColor="#ff6926" />
          <stop offset="1" stopColor="#f95015" />
        </linearGradient>
        <linearGradient id={`${id}-rim`} x2=".26" y2="1">
          <stop stopColor="#fff" stopOpacity=".85" />
          <stop offset=".48" stopColor="#fff" stopOpacity=".25" />
          <stop offset="1" stopColor="#ffe9c3" stopOpacity=".08" />
        </linearGradient>
        <linearGradient id={`${id}-fold`} x1=".8" y1=".15" x2=".18" y2=".84">
          <stop stopColor="#fff5df" />
          <stop offset=".6" stopColor="#ffdba4" />
          <stop offset="1" stopColor="#ffb360" />
        </linearGradient>
        <radialGradient id={`${id}-shadow`}>
          <stop stopColor="#37241c" stopOpacity=".24" />
          <stop offset="1" stopColor="#37241c" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx="54" cy="80" rx="43" ry="7" fill={paint("shadow")} />
      <g className="source-art-back">
        <rect x="29" y="10" width="54" height="68" rx="9" fill="#96989e" />
        <rect
          x="29"
          y="8"
          width="54"
          height="68"
          rx="9"
          fill={paint("silver")}
          stroke={paint("rim")}
        />
      </g>
      <g className="source-art-middle">
        <rect
          x="29"
          y="6"
          width="54"
          height="68"
          rx="9"
          fill={paint("ivory")}
          stroke={paint("rim")}
        />
      </g>
      <g className="source-art-front">
        <path d={sheet} fill="#d33e10" transform="translate(0 1.8)" />
        <path d={sheet} fill={paint("orange")} stroke={paint("rim")} />
        <path
          className="source-art-fold"
          d={fold}
          fill={paint("fold")}
          stroke={paint("rim")}
        />
        <g className="source-art-glyph">
          {video ? (
            <path
              fill="#fff"
              d="M47.5 36.5Q47.5 32.5 51 34.5L68.2 44.6Q72 47 68.2 49.4L51 59.5Q47.5 61.5 47.5 57.5Z"
            />
          ) : (
            <path
              d="M41 45V49M46 41V53M51 34V60M56 39V55M61 36V58M66 42V52M71 45V49"
              stroke="#fff"
              strokeWidth="2.8"
              strokeLinecap="round"
            />
          )}
        </g>
      </g>
    </svg>
  );
}
