"use client";
import { useEffect, useState } from "react";

/** One styled tooltip for every chart: shows the <title> text of the SVG shape under the pointer
 *  (hover with a mouse, tap on a phone). The native tooltip is blanked while ours is showing. */
export function ChartTips() {
  const [tip, setTip] = useState<{ text: string; x: number; y: number } | null>(null);
  useEffect(() => {
    let blanked: { node: Text; text: string } | null = null;
    const restore = () => { if (blanked) { blanked.node.nodeValue = blanked.text; blanked = null; } };
    const titleOf = (target: EventTarget | null): SVGTitleElement | null => {
      let el = target instanceof Element ? target : null;
      while (el && !(el instanceof SVGSVGElement)) {
        const t = Array.from(el.children).find((c): c is SVGTitleElement => c.tagName.toLowerCase() === "title");
        if (t) return t;
        el = el.parentElement;
      }
      return null;
    };
    const show = (e: PointerEvent) => {
      const t = titleOf(e.target);
      if (!t) { restore(); setTip(null); return; }
      const node = t.firstChild as Text | null;
      const text = blanked && blanked.node === node ? blanked.text : node?.nodeValue ?? "";
      if (!text) return;
      if (!(blanked && blanked.node === node)) { restore(); if (node) { blanked = { node, text }; node.nodeValue = ""; } }
      setTip({ text, x: e.clientX, y: e.clientY });
    };
    const hide = () => { restore(); setTip(null); };
    document.addEventListener("pointerover", show);
    document.addEventListener("pointermove", show);
    document.addEventListener("pointerdown", show);
    document.addEventListener("pointerout", hide);
    return () => {
      document.removeEventListener("pointerover", show);
      document.removeEventListener("pointermove", show);
      document.removeEventListener("pointerdown", show);
      document.removeEventListener("pointerout", hide);
      restore();
    };
  }, []);
  if (!tip) return null;
  const right = typeof window !== "undefined" && tip.x > window.innerWidth * 0.6;
  return (
    <div className="chart-tip chart-tip-fixed" role="tooltip"
         style={{ top: tip.y + 14, [right ? "right" : "left"]: right ? window.innerWidth - tip.x + 8 : tip.x + 12 }}>
      {tip.text}
    </div>
  );
}
