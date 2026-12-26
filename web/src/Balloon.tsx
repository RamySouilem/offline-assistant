/** The number that ties a statement to its source. Filled when the source is really used. */
export function Balloon({ number, filled }: { number: number; filled: boolean }) {
  return <span className={filled ? "balloon filled" : "balloon"}>{number}</span>;
}
