import { verdictOf } from "../lib/verdict";

const LABELS = ["accumulate", "hold", "reduce", "avoid", "insufficient evidence"] as const;

const TERMS: Array<[string, string]> = [
  ["Confidence", "How strong and recent the data behind a view is. High means solid data. Low means treat it as a rough guide."],
  ["Score (0-100)", "A summary of many checks on one side of a company. Higher is better. A score is a reading, not a prediction."],
  ["Today and Month", "How much the share price moved since the last close, and over about one month."],
  ["Large, Mid and Small cap", "Company size by market value. Large companies are usually steadier. Small ones can move a lot more."],
  ["Market mood", "A one-line read of how many stocks rose against how many fell today."],
];

/** Static help for a first-time reader. No data, so no loading or error states. */
export function LearnView() {
  return (
    <section className="ln-page sb fit">
      <div className="sb-head">
        <div>
          <h1 className="sb-title">Learn</h1>
          <p className="sb-sub">How to read what you see here, in plain words.</p>
        </div>
      </div>
      <div className="ln-grid">
        <div className="sb-card" data-testid="learn-labels">
          <h3>What our views mean</h3>
          <p className="sb-sub">Every company gets one label. Here is what each one says.</p>
          <dl className="ln-list">
            {LABELS.map((l) => {
              const v = verdictOf(l, false);
              return (
                <div key={l}>
                  <dt>{l}</dt>
                  <dd><b>{v.headline}.</b> {v.detail}</dd>
                </div>
              );
            })}
          </dl>
        </div>
        <div className="sb-card">
          <h3>Words you will see</h3>
          <dl className="ln-list">
            {TERMS.map(([t, d]) => (
              <div key={t}>
                <dt>{t}</dt>
                <dd>{d}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="sb-card" data-testid="learn-not">
          <h3>What this tool is not</h3>
          <ul className="ln-not">
            <li>It is research for learning. It is not investment advice.</li>
            <li>It does not place trades or connect to your broker.</li>
            <li>It cannot predict prices. Views can be wrong.</li>
            <li>You make the decision. Check the evidence on each company page and talk to a registered adviser if unsure.</li>
          </ul>
        </div>
      </div>
    </section>
  );
}
