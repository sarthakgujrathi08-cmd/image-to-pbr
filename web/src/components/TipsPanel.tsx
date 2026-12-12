import { CheckIcon } from "./icons";

const TIPS = [
  {
    title: "Shoot straight-on",
    body: "Keep the camera parallel to the surface so texture details aren't skewed by perspective.",
  },
  {
    title: "Use soft, diffuse light",
    body: "Overcast daylight or a diffused lamp keeps highlights from clipping and preserves detail.",
  },
  {
    title: "Avoid shadows",
    body: "Your own shadow or hard cast shadows get baked in as fake height and roughness.",
  },
  {
    title: "Fill the frame",
    body: "Crop to the material itself. More pixels of the surface means sharper generated maps.",
  },
];

export default function TipsPanel() {
  return (
    <section className="card p-4" aria-labelledby="tips-heading">
      <div className="flex items-center gap-2">
        <CheckIcon className="h-4 w-4 text-brand-500" />
        <h2 id="tips-heading" className="text-sm font-semibold">
          Best results
        </h2>
      </div>
      <ul className="mt-3 space-y-3">
        {TIPS.map((tip) => (
          <li key={tip.title} className="flex gap-2.5">
            <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500" />
            <div>
              <p className="text-xs font-medium text-zinc-800 dark:text-zinc-200">
                {tip.title}
              </p>
              <p className="mt-0.5 text-xs leading-relaxed text-zinc-600 dark:text-zinc-400">
                {tip.body}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
