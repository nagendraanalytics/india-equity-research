/** Invisible full-height strips, one per data point, each carrying a <title> so ChartTips can show a
 *  value readout anywhere along a line or area chart, not only on the dots. */
export function HoverStrips({ n, x, top, height, left, right, text }: {
  n: number; x: (i: number) => number; top: number; height: number; left: number; right: number; text: (i: number) => string;
}) {
  if (n < 1) return null;
  const step = n > 1 ? (right - left) / (n - 1) : right - left;
  return (
    <g data-testid="hover-strips">
      {Array.from({ length: n }, (_, i) => (
        <rect key={i} x={x(i) - step / 2} y={top} width={step} height={height} fill="transparent"><title>{text(i)}</title></rect>
      ))}
    </g>
  );
}
