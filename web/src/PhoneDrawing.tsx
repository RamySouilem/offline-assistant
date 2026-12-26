import type { ReactNode } from "react";

/** Turns a flat drawing into a plate lying on the ground, seen from a corner. */
const ISOMETRIC = "matrix(0.866 0.5 -0.866 0.5 0 0)";
const WIDTH = 88;
const HEIGHT = 176;

/** Where each balloon sits, and the line from the part to it. */
const CALLOUTS = [
  { x: 116, y: 118, line: "M6 154 42 118H103" },
  { x: -138, y: 212, line: "M-77 290-138 229V212" },
  { x: 116, y: 176, line: "M27 206 57 176H103" },
];

type Props = {
  /** The number of the part to highlight. */
  active: number | null;
  onActive: (part: number | null) => void;
  onPick: (part: number) => void;
};

/**
 * A phone taken apart, with one balloon for each example question.
 * Hidden from screen readers: the numbered list of examples says the same.
 */
export function PhoneDrawing({ active, onActive, onPick }: Props) {
  const part = (number: number) => (active === number ? "part active" : "part");
  return (
    <svg className="drawing" viewBox="-160 -8 300 424" aria-hidden="true">
      <Layer level={3}>
        <Plate width={WIDTH} height={HEIGHT} radius={13} />
        <rect className="detail" x="5" y="5" width={WIDTH - 10} height={HEIGHT - 10} rx="9" />
        <path className="detail" d="M36 11h16" />
      </Layer>
      <Layer level={2}>
        <Plate width={WIDTH} height={HEIGHT} radius={13} />
        <rect className="detail" x="12" y="66" width="64" height="82" rx="3" />
        <path className="detail" d="M10 26h24v12h20V26h24v32H10z" />
        <path className="detail" d="M18 34h9v9h-9zM62 34h9v16h-9zM42 46h12v6H42z" />
        <path className="detail" d="M34 156v9m6-9v9m6-9v9" />
        <circle className={part(3)} cx="44" cy="15" r="7" />
        <circle className="detail" cx="44" cy="15" r="2.5" />
        <rect className={part(2)} x="60" y="153" width="17" height="13" rx="2" />
      </Layer>
      <Layer level={1}>
        <g transform="translate(14 68)">
          <Plate width={60} height={78} radius={3} className={part(1)} />
          <path className="detail" d="M0 11h60M22 11V0m16 11V0" />
        </g>
      </Layer>
      <Layer level={0}>
        <Plate width={WIDTH} height={HEIGHT} radius={13} />
        <rect className="detail" x="28" y="12" width="32" height="18" rx="9" />
        <circle className="detail" cx="37" cy="21" r="5" />
        <circle className="detail" cx="51" cy="21" r="5" />
      </Layer>
      {CALLOUTS.map(({ x, y, line }, index) => (
        <g
          key={line}
          className="callout"
          onClick={() => onPick(index + 1)}
          onPointerEnter={() => onActive(index + 1)}
          onPointerLeave={() => onActive(null)}
        >
          <path className="leader" d={line} />
          <circle className="callout-balloon" cx={x} cy={y} r="13" />
          <text x={x} y={y + 5.5}>
            {index + 1}
          </text>
        </g>
      ))}
    </svg>
  );
}

/** One level of the taken-apart phone. The levels move apart when the page opens. */
function Layer({ level, children }: { level: number; children: ReactNode }) {
  return (
    <g className={`layer level-${level}`}>
      <g transform={ISOMETRIC}>{children}</g>
    </g>
  );
}

function Plate({
  width,
  height,
  radius,
  className = "part",
}: {
  width: number;
  height: number;
  radius: number;
  className?: string;
}) {
  return (
    <>
      {/* The same shape a little lower each time gives the plate its edge. */}
      {[5, 4, 3, 2, 1].map((depth) => (
        <rect key={depth} className="edge" x={depth} y={depth} width={width} height={height} rx={radius} />
      ))}
      <rect className={className} width={width} height={height} rx={radius} />
    </>
  );
}
