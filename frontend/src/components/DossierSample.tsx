import { AlertTriangle } from "lucide-react";
import type { TFunc } from "../i18n";

/** Illustrative dossier card used on the home and method pages. */
export default function DossierSample({ t }: { t: TFunc }) {
  return (
    <aside className="dossier-sample" aria-label={t("sample.label")}>
      <div className="dossier-sample-top">
        <span className="dossier-sample-label">{t("sample.label")}</span>
        <span className="dossier-sample-free">{t("sample.free")}</span>
      </div>
      <div className="dossier-sample-company">
        <strong>{t("sample.company")}</strong>
        <span>{t("sample.meta")}</span>
      </div>
      <div className="dossier-sample-score">
        <div className="dossier-sample-score-num">
          <span>78</span>
          <small>/100</small>
        </div>
        <div className="dossier-sample-score-caption">
          <span>{t("sample.scoreLabel")}</span>
          <strong>{t("sample.band")}</strong>
        </div>
      </div>
      <div className="dossier-sample-metrics">
        <div>
          <span>{t("sample.turnover")}</span>
          <strong>{t("sample.turnoverValue")}</strong>
        </div>
        <div>
          <span>{t("sample.netIncome")}</span>
          <strong>{t("sample.netIncomeValue")}</strong>
        </div>
        <div>
          <span>{t("sample.equity")}</span>
          <strong>{t("sample.equityValue")}</strong>
        </div>
      </div>
      <div className="dossier-sample-flag">
        <div className="dossier-sample-flag-tag">
          <AlertTriangle size={13} /> {t("sample.flagTag")}
        </div>
        <strong>{t("sample.flagTitle")}</strong>
        <p>{t("sample.flagText")}</p>
      </div>
      <p className="dossier-sample-note">{t("sample.note")}</p>
    </aside>
  );
}
