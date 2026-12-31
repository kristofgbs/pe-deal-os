import type { Lang, PublicLegal } from "./publicTypes";

export interface LegalSection {
  h: string;
  p: string[];
}

export interface LegalDoc {
  title: string;
  updated: string;
  intro: string;
  sections: LegalSection[];
}

function entityLine(legal: PublicLegal): string {
  const parts = [legal.company_legal_name, legal.company_vat ? `BE ${legal.company_vat}` : "", legal.company_address]
    .map((p) => (p || "").trim())
    .filter(Boolean);
  return parts.join(" · ");
}

export function privacyDoc(lang: Lang, legal: PublicLegal): LegalDoc {
  const entity = entityLine(legal);
  const email = legal.support_email || "privacy@yourdomain.be";
  if (lang === "en") {
    return {
      title: "Privacy policy",
      updated: "Last updated: 31 December 2026",
      intro:
        "Praes processes a minimum of personal data to deliver free public-filing analyses, IC dossiers and sector screening. We never sell personal data.",
      sections: [
        {
          h: "1. Who is responsible",
          p: [
            entity || "The operator of this website, as identified in the footer and the terms of service.",
            `Contact for privacy questions: ${email}.`,
          ],
        },
        {
          h: "2. Which data we process",
          p: [
            "Enterprise numbers and free-text search criteria you enter. These are public company identifiers, not personal data.",
            "Optional e-mail address and company or fund name you provide when requesting a custom screening or choosing to receive a weekly digest. These are used only to deliver the service and handle your request.",
            "An anonymous, salted hash of your IP address and a date key, used solely to enforce daily rate limits. The raw IP address is not stored in that table.",
            "Technical logs relating to security and generation of reports.",
          ],
        },
        {
          h: "3. Why we process it",
          p: [
            "To deliver the free service: creating reports, showing screening results and, if you supplied an address, sending a weekly digest.",
            "For our legitimate interest in securing the service and preventing abuse, using rate limiting and audit logs.",
          ],
        },
        {
          h: "4. Which sources we use",
          p: [
            "The previews and dossiers are based on public data from the KBO/BCE (FPS Economy) and annual accounts filed with the National Bank of Belgium (NBB). We never publish non-public information and do not include personal details about directors beyond what is already in public filings.",
          ],
        },
        {
          h: "5. How long we retain data",
          p: [
            "Rate-limit records are kept for the current and following day at most.",
            "Report, screening and contact records are kept for as long as needed for the service.",
            "Generated reports remain accessible through their secure link. You can ask us to delete a record earlier.",
          ],
        },
        {
          h: "6. Processors and third parties",
          p: [
            "We use specialised providers under data processing agreements: our hosting provider, our e-mail provider if a digest or notification is sent, and optionally an EU-hosted or approved language model for writing the analytical summary. Only the public company data needed for the dossier is sent to the language model; your e-mail address is not.",
          ],
        },
        {
          h: "7. Your rights",
          p: [
            `You can request access, correction or deletion of your personal data, restrict processing or object to it, and withdraw consent at any time. Contact ${email}. You also have the right to lodge a complaint with the Belgian Data Protection Authority (Gegevensbeschermingsautoriteit, drukpersstraat 35, 1000 Brussels).`,
          ],
        },
        {
          h: "8. Cookies",
          p: [
            "This website uses no tracking or advertising cookies. We only store a single local browser preference for the interface language.",
          ],
        },
      ],
    };
  }
  return {
    title: "Privacyverklaring",
    updated: "Laatst bijgewerkt: 31 december 2026",
    intro:
      "Praes verwerkt zo weinig mogelijk persoonsgegevens om gratis analyses op basis van openbare jaarrekeningen, IC-dossiers en sector screening te leveren. We verkopen nooit persoonsgegevens.",
    sections: [
      {
        h: "1. Wie is verantwoordelijk",
        p: [
          entity || "De exploitant van deze website, zoals vermeld in de voettekst en de algemene voorwaarden.",
          `Contact voor privacyvragen: ${email}.`,
        ],
      },
      {
        h: "2. Welke gegevens we verwerken",
        p: [
          "Ondernemingsnummers en vrije zoekcriteria die je ingeeft. Dat zijn openbare ondernemingsidentificatoren, geen persoonsgegevens.",
          "Optioneel e-mailadres en optionele naam van je bedrijf of fonds bij een maatwerkaanvraag of als je een wekelijkse digest wil ontvangen. Die gebruiken we enkel om de dienst te leveren en je aanvraag op te volgen.",
          "Een anonieme, gesalte hash van je IP-adres met datum, enkel om daglimieten te handhaven. Het ruwe IP-adres wordt daarvoor niet bewaard.",
          "Technische logboeken over beveiliging en het aanmaken van rapporten.",
        ],
      },
      {
        h: "3. Waarom we verwerken",
        p: [
          "Om de gratis dienst te leveren: rapporten aanmaken, screeningsresultaten tonen en, als je een adres opgaf, een wekelijkse digest versturen.",
          "Voor ons gerechtvaardigd belang om de dienst te beveiligen en misbruik te voorkomen, met daglimieten en auditlogboeken.",
        ],
      },
      {
        h: "4. Welke bronnen we gebruiken",
        p: [
          "De previews en dossiers steunen op openbare gegevens van de KBO/BCE (FOD Economie) en neergelegde jaarrekeningen bij de Nationale Bank van België (NBB). We publiceren nooit niet-openbare informatie en nemen geen persoonsgegevens over bestuurders op verder dan wat al in openbare neerleggingen staat.",
        ],
      },
      {
        h: "5. Hoe lang we gegevens bewaren",
        p: [
          "Registraties voor daglimieten bewaren we hoogstens tot de dag erna.",
          "Rapporten, screeningen en contactaanvragen bewaren we zolang nodig voor de dienst.",
          "Aangemaakte rapporten blijven bereikbaar via hun beveiligde link. Je kan ons vragen ze eerder te verwijderen.",
        ],
      },
      {
        h: "6. Verwerkers en derden",
        p: [
          "We doen een beroep op gespecialiseerde leveranciers onder verwerkersovereenkomst: onze hostingprovider, onze e-mailprovider als er een digest of melding verstuurd wordt en optioneel een in de EU gehost of goedgekeurd taalmodel voor de analytische samenvatting. Naar het taalmodel gaan enkel de openbare bedrijfsgegevens die nodig zijn voor het dossier; je e-mailadres niet.",
        ],
      },
      {
        h: "7. Je rechten",
        p: [
          `Je kan inzage, correctie of verwijdering van je persoonsgegevens vragen, de verwerking beperken of er bezwaar tegen maken, en je toestemming altijd intrekken. Contacteer ${email}. Je kan ook een klacht indienen bij de Gegevensbeschermingsautoriteit (Drukpersstraat 35, 1000 Brussel).`,
        ],
      },
      {
        h: "8. Cookies",
        p: [
          "Deze website gebruikt geen tracking- of advertentiecookies. We bewaren enkel één lokale browservoorkeur voor de taal van de interface.",
        ],
      },
    ],
  };
}

export function termsDoc(lang: Lang, legal: PublicLegal): LegalDoc {
  const entity = entityLine(legal);
  const email = legal.support_email || "support@yourdomain.be";
  if (lang === "en") {
    return {
      title: "Terms of service",
      updated: "Last updated: 31 December 2026",
      intro:
        "These terms govern the use of Praes: free previews, IC dossiers, weekly sector screening and custom screening. By using the service you accept these terms.",
      sections: [
        {
          h: "1. The service",
          p: [
            "Praes provides analytical briefings on Belgian companies based exclusively on public data from the KBO/BCE and annual accounts filed with the NBB. The service combines deterministic calculations with a written summary generated from the underlying figures.",
          ],
        },
        {
          h: "2. No investment, legal or tax advice",
          p: [
            "The previews, dossiers and screening updates are informational and analytical. They are not investment, legal, tax or accounting advice, nor an offer or recommendation to buy, sell or value a company. Annual accounts are historical and may be incomplete, abbreviated or outdated. You remain responsible for your own due diligence and decisions.",
          ],
        },
        {
          h: "3. Free access",
          p: [
            "Previews, IC dossiers and weekly sector screening are provided free of charge. No account, payment or credit card is required.",
            "We may adjust daily rate limits to keep the service available for everyone.",
          ],
        },
        {
          h: "4. Availability, errors and liability",
          p: [
            "We strive for reliable availability but cannot guarantee uninterrupted access to public sources or third-party providers. If a dossier cannot be generated due to a technical error, it is marked as failed and you can retry from the homepage.",
            "To the maximum extent permitted by Belgian law, our liability for indirect or consequential damage is excluded. Nothing in these terms limits rights that consumers cannot waive by law.",
          ],
        },
        {
          h: "5. Acceptable use",
          p: [
            "You may not scrape the service, resell previews or dossiers, circumvent daily limits, or use the service for unlawful purposes. We may block access in case of abuse.",
          ],
        },
        {
          h: "6. Operator and applicable law",
          p: [
            entity || "The operator is identified in the footer of this website.",
            `Questions about the service or these terms: ${email}.`,
            "Belgian law applies. Consumers may bring proceedings before the competent court in their place of residence. The Belgian Consumer Mediation Service is available for consumer disputes.",
          ],
        },
      ],
    };
  }
  return {
    title: "Algemene voorwaarden",
    updated: "Laatst bijgewerkt: 31 december 2026",
    intro:
      "Deze voorwaarden regelen het gebruik van Praes: gratis previews, IC-dossiers, wekelijkse sector screening en maatwerk screening. Door de dienst te gebruiken aanvaard je deze voorwaarden.",
    sections: [
      {
        h: "1. De dienst",
        p: [
          "Praes levert analytische briefings over Belgische bedrijven op basis van uitsluitend openbare gegevens van de KBO/BCE en neergelegde jaarrekeningen bij de NBB. De dienst combineert deterministische berekeningen met een geschreven samenvatting op basis van de onderliggende cijfers.",
        ],
      },
      {
        h: "2. Geen beleggings-, juridisch of fiscaal advies",
        p: [
          "Previews, dossiers en screening-updates zijn informatief en analytisch. Het zijn geen beleggings-, juridisch, fiscaal of boekhoudkundig advies, en evenmin een aanbod of aanbeveling om een onderneming te kopen, verkopen of waarderen. Jaarrekeningen zijn historisch en kunnen onvolledig, verkort of verouderd zijn. Je blijft zelf verantwoordelijk voor je due diligence en je beslissingen.",
        ],
      },
      {
        h: "3. Gratis toegang",
        p: [
          "Previews, IC-dossiers en wekelijkse sector screening zijn gratis. Er is geen account, betaling of creditcard nodig.",
          "We kunnen daglimieten aanpassen om de dienst voor iedereen beschikbaar te houden.",
        ],
      },
      {
        h: "4. Beschikbaarheid, fouten en aansprakelijkheid",
        p: [
          "We streven naar betrouwbare beschikbaarheid maar kunnen geen ononderbroken toegang tot openbare bronnen of externe leveranciers garanderen. Als een dossier door een technische fout niet kan worden aangemaakt, wordt het als mislukt gemarkeerd en kan je het opnieuw proberen vanaf de startpagina.",
          "Voor zover het Belgisch recht dat toelaat, is onze aansprakelijkheid voor indirecte schade of gevolgschade uitgesloten. Niets in deze voorwaarden beperkt rechten die consumenten niet wettelijk kunnen afzien.",
        ],
      },
      {
        h: "5. Toegestaan gebruik",
        p: [
          "Je mag de dienst niet scrapen, previews of dossiers niet doorverkopen, daglimieten niet omzeilen en de dienst niet gebruiken voor onwettige doeleinden. Bij misbruik kunnen we de toegang blokkeren.",
        ],
      },
      {
        h: "6. Exploitant en toepasselijk recht",
        p: [
          entity || "De exploitant wordt vermeld in de voettekst van deze website.",
          `Vragen over de dienst of deze voorwaarden: ${email}.`,
          "Het Belgisch recht is van toepassing. Consumenten kunnen hun vordering brengen voor de bevoegde rechtbank van hun woonplaats. Voor consumentengeschillen staat de Belgische Consumentenombudsdienst ter beschikking.",
        ],
      },
    ],
  };
}
