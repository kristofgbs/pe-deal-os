import { ArrowRight, Check, FileText, Sparkles } from "lucide-react";
import type { TFunc } from "../i18n";

interface Props {
  t: TFunc;
  onOpenReport: () => void;
  onOpenRadar: () => void;
}

export default function AccessCards({ t, onOpenReport, onOpenRadar }: Props) {
  return (
    <div className="access-grid">
      <article className="access-card">
        <div className="access-card-top">
          <span className="access-icon"><FileText size={18} /></span>
          <span className="access-tag">{t("pricing.card1.tag")}</span>
        </div>
        <h3 className="serif">{t("pricing.card1.name")}</h3>
        <p className="access-desc">{t("pricing.card1.desc")}</p>
        <ul className="access-list">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <li key={i}><Check size={15} /> {t(`pricing.card1.f${i}`)}</li>
          ))}
        </ul>
        <button type="button" className="btn btn-ghost btn-block btn-lg" onClick={onOpenReport}>
          {t("pricing.card1.cta")} <ArrowRight size={15} />
        </button>
      </article>

      <article className="access-card access-card-dark">
        <div className="access-card-top">
          <span className="access-icon"><Sparkles size={18} /></span>
          <span className="access-tag">{t("pricing.card2.tag")}</span>
        </div>
        <h3 className="serif">{t("pricing.card2.name")}</h3>
        <p className="access-desc">{t("pricing.card2.desc")}</p>
        <ul className="access-list">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <li key={i}><Check size={15} /> {t(`pricing.card2.f${i}`)}</li>
          ))}
        </ul>
        <button type="button" className="btn btn-brass btn-block btn-lg" onClick={onOpenRadar}>
          {t("pricing.card2.cta")} <ArrowRight size={15} />
        </button>
      </article>
    </div>
  );
}
