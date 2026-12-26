import type { ReactNode } from "react";

/** Turns a flat drawing into a plate lying on the ground, seen from a corner. */
const ISOMETRIC = "matrix(0.866 0.5 -0.866 0.5 0 0)";
const WIDTH = 108;
const HEIGHT = 148;

/** Where each balloon sits, and the line from the part to it. */
const CALLOUTS = [
  { x: 122, y: 262, line: "M12 309 59 262H109" },
  { x: -148, y: 124, line: "M-12 172-60 124H-135" },
  { x: 122, y: 8, line: "M56 52 100 8H109" },
];

type Props = {
  /** The number of the part to highlight. */
  active: number | null;
  onActive: (part: number | null) => void;
  onPick: (part: number) => void;
};

/**
 * The library taken apart: a page, a map and a phone, with one balloon for each example question.
 * Hidden from screen readers: the numbered list of examples says the same.
 */
export function LibraryDrawing({ active, onActive, onPick }: Props) {
  const part = (number: number) => (active === number ? "part active" : "part");
  return (
    <svg className="drawing" viewBox="-164 -8 302 400" aria-hidden="true">
      <Layer level={2}>
        <g transform="translate(16 0)">
          <Plate width={76} height={HEIGHT} radius={12} />
          <path className="detail" d="M8 20h20v12h20V20h20v26H8z" />
          <path className="detail" d="M14 26h8v8h-8zM54 26h8v13h-8z" />
          <circle className="detail" cx="38" cy="13" r="5" />
          <rect className={part(1)} x="12" y="54" width="52" height="68" rx="3" />
          <path className="detail" d="M12 64h52M30 64V54m16 10V54" />
          <path className="detail" d="M30 131v8m8-8v8m8-8v8" />
        </g>
      </Layer>
      <Layer level={1}>
        <Plate width={WIDTH} height={HEIGHT} radius={3} />
        <path className="detail" d="M14 62c-6-30 20-50 44-46s42 22 36 48-22 40-42 42-32-18-38-44z" />
        <path className="detail" d="M26 60c-4-20 14-34 32-31s28 15 24 33-15 28-29 29-23-12-27-31z" />
        <path className={part(2)} d="M40 59c-2-10 7-17 16-15s13 8 11 17-8 13-14 13-11-6-13-15z" />
        <path className="detail" d="M0 118c22-10 34 12 58 2s26-20 50-12M0 126c24-10 36 12 60 2s26-20 48-12" />
      </Layer>
      <Layer level={0}>
        <Plate width={WIDTH} height={HEIGHT} radius={3} />
        <path className="detail" d="M12 16h40M12 30h38M12 40h38M12 50h34M12 60h38" />
        <rect className={part(3)} x="60" y="14" width="36" height="46" />
        <circle className="detail" cx="78" cy="30" r="8" />
        <path className="detail" d="M64 60c0-22 28-22 28 0" />
        <path className="detail" d="M12 78h84M12 88h78M12 98h84M12 108h70M12 124h84M12 134h52" />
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

/** One level of the drawing. The levels move apart when the page opens. */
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
