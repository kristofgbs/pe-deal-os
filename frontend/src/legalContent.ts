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
      updated: "Last updated: 27 December 2026",
      intro:
        "Praes processes a minimum of personal data to deliver public-filing analyses, paid dossiers and sector screening subscriptions. We never sell personal data.",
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
            "E-mail address and optional company or fund name you provide when ordering a dossier, starting a radar or requesting a custom radar. These are used to deliver the service, send the report or weekly radar, and handle billing.",
            "An anonymous, salted hash of your IP address and a date key, used solely to enforce the daily preview limit. The raw IP address is not stored in that table.",
            "Technical logs relating to security, payments and generation of reports. Card and payment details are processed directly by Stripe; we never receive or store your card number.",
          ],
        },
        {
          h: "3. Why we process it",
          p: [
            "To perform the contract with you: creating reports, sending weekly radar digests, managing subscriptions and payments.",
            "For our legitimate interest in securing the service and preventing abuse, using rate limiting and audit logs.",
            "To comply with legal obligations such as accounting and tax administration.",
          ],
        },
        {
          h: "4. Which sources we use",
          p: [
            "The free preview and dossiers are based on public data from the KBO/BCE (FPS Economy) and annual accounts filed with the National Bank of Belgium (NBB). We never publish non-public information and do not include personal details about directors beyond what is already in public filings.",
          ],
        },
        {
          h: "5. How long we retain data",
          p: [
            "Preview rate-limit records are kept for the current and following day at most.",
            "Order, report and subscription records are kept for as long as needed for the service and to meet legal retention obligations.",
            "Generated reports remain accessible through your personal secure link. You can ask us to delete them earlier.",
          ],
        },
        {
          h: "6. Processors and third parties",
          p: [
            "We use specialised providers under data processing agreements: Stripe (payments), our e-mail provider (delivery of reports and radar digests), our hosting provider, and optionally an EU-hosted or approved language model for writing the analytical summary. Only the public company data needed for the dossier is sent to the language model; your e-mail address is not.",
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
            "This website uses no tracking or advertising cookies. We only store a single local browser preference for the interface language. Payment pages of Stripe may set their own strictly necessary cookies.",
          ],
        },
      ],
    };
  }
  return {
    title: "Privacyverklaring",
    updated: "Laatst bijgewerkt: 27 december 2026",
    intro:
      "Praes verwerkt zo weinig mogelijk persoonsgegevens om analyses op basis van openbare jaarrekeningen, betaalde dossiers en sector screening-abonnementen te leveren. We verkopen nooit persoonsgegevens.",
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
          "E-mailadres en optionele naam van je bedrijf of fonds bij de bestelling van een dossier, een radar of een maatwerkaanvraag. Die gebruiken we om de dienst te leveren, het rapport of de wekelijkse radar te versturen en de facturatie op te volgen.",
          "Een anonieme, gesalte hash van je IP-adres met datum, enkel om de daglimiet voor previews te handhaven. Het ruwe IP-adres wordt daarvoor niet bewaard.",
          "Technische logboeken over beveiliging, betalingen en het aanmaken van rapporten. Kaart- en betaalgegevens worden rechtstreeks door Stripe verwerkt; wij ontvangen of bewaren je kaartnummer nooit.",
        ],
      },
      {
        h: "3. Waarom we verwerken",
        p: [
          "Voor de uitvoering van de overeenkomst: rapporten aanmaken, wekelijkse radar-digests versturen, abonnementen en betalingen beheren.",
          "Voor ons gerechtvaardigd belang om de dienst te beveiligen en misbruik te voorkomen, met daglimieten en auditlogboeken.",
          "Om te voldoen aan wettelijke verplichtingen, zoals boekhouding en belastingadministratie.",
        ],
      },
      {
        h: "4. Welke bronnen we gebruiken",
        p: [
          "De gratis preview en de dossiers steunen op openbare gegevens van de KBO/BCE (FOD Economie) en neergelegde jaarrekeningen bij de Nationale Bank van België (NBB). We publiceren nooit niet-openbare informatie en nemen geen persoonsgegevens over bestuurders op verder dan wat al in openbare neerleggingen staat.",
        ],
      },
      {
        h: "5. Hoe lang we gegevens bewaren",
        p: [
          "Registraties voor de daglimiet van previews bewaren we hoogstens tot de dag erna.",
          "Bestellingen, rapporten en abonnementen bewaren we zolang nodig voor de dienst en de wettelijke bewaartermijnen.",
          "Aangemaakte rapporten blijven bereikbaar via je persoonlijke beveiligde link. Je kan ons vragen ze eerder te verwijderen.",
        ],
      },
      {
        h: "6. Verwerkers en derden",
        p: [
          "We doen een beroep op gespecialiseerde leveranciers onder verwerkersovereenkomst: Stripe (betalingen), onze e-mailprovider (levering van rapporten en radar-digests), onze hostingprovider en optioneel een in de EU gehost of goedgekeurd taalmodel voor de analytische samenvatting. Naar het taalmodel gaan enkel de openbare bedrijfsgegevens die nodig zijn voor het dossier; je e-mailadres niet.",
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
          "Deze website gebruikt geen tracking- of advertentiecookies. We bewaren enkel één lokale browservoorkeur voor de taal van de interface. Betaalpagina's van Stripe kunnen eigen strikt noodzakelijke cookies plaatsen.",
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
      updated: "Last updated: 27 December 2026",
      intro:
        "These terms govern the use of Praes: free previews, paid IC dossiers, weekly sector screening and custom screening. By using the service you accept these terms.",
      sections: [
        {
          h: "1. The service",
          p: [
            "Praes provides analytical briefings on Belgian companies based exclusively on public data from the KBO/BCE and annual accounts filed with the NBB. The service combines deterministic calculations with a written summary generated by a language model. Generated texts are checked against the underlying figures.",
          ],
        },
        {
          h: "2. No investment, legal or tax advice",
          p: [
            "The previews, dossiers and screening updates are informational and analytical. They are not investment, legal, tax or accounting advice, nor an offer or recommendation to buy, sell or value a company. Annual accounts are historical and may be incomplete, abbreviated or outdated. You remain responsible for your own due diligence and decisions.",
          ],
        },
        {
          h: "3. Prices and payment",
          p: [
            "IC dossier: €29 one-off, excluding VAT. Weekly Sector Screening: €49 per month, excluding VAT. Custom Screening: €299 per month, excluding VAT. Prices are shown in euro and charged via Stripe. The amount due is always determined server-side and confirmed before payment.",
            "Subscriptions renew monthly until cancelled. You can cancel at any time with effect from the next renewal; a cancellation link or management link is provided with each subscription.",
          ],
        },
        {
          h: "4. Right of withdrawal and instant delivery",
          p: [
            "Consumers have a 14-day right of withdrawal for distance contracts. For the digital IC dossier, which is supplied immediately, you expressly request instant delivery and acknowledge that you lose the right of withdrawal once the dossier has been delivered. You confirm this with the mandatory waiver checkbox before payment.",
            "For the radar subscriptions you may withdraw within 14 days, unless the service has started with your prior explicit consent.",
          ],
        },
        {
          h: "5. Availability, errors and liability",
          p: [
            "We strive for reliable availability but cannot guarantee uninterrupted access to public sources or third-party providers. If a paid dossier cannot be generated due to a technical error, it is marked as failed, you are notified, and you are entitled to a new attempt or a refund.",
            "To the maximum extent permitted by Belgian law, our liability for indirect or consequential damage is excluded. Nothing in these terms limits rights that consumers cannot waive by law.",
          ],
        },
        {
          h: "6. Acceptable use",
          p: [
            "You may not scrape the service, resell previews or dossiers, circumvent daily limits, or use the service for unlawful purposes. We may block access in case of abuse.",
          ],
        },
        {
          h: "7. Operator and applicable law",
          p: [
            entity || "The operator is identified in the footer of this website.",
            `Questions about orders or these terms: ${email}.`,
            "Belgian law applies. Consumers may bring proceedings before the competent court in their place of residence. The Belgian Consumer Mediation Service is available for consumer disputes.",
          ],
        },
      ],
    };
  }
  return {
    title: "Algemene voorwaarden",
    updated: "Laatst bijgewerkt: 27 december 2026",
    intro:
      "Deze voorwaarden regelen het gebruik van Praes: gratis previews, betaalde IC-dossiers, wekelijkse sector screening en maatwerk screening. Door de dienst te gebruiken aanvaard je deze voorwaarden.",
    sections: [
      {
        h: "1. De dienst",
        p: [
          "Praes levert analytische briefings over Belgische bedrijven op basis van uitsluitend openbare gegevens van de KBO/BCE en neergelegde jaarrekeningen bij de NBB. De dienst combineert deterministische berekeningen met een geschreven samenvatting gegenereerd door een taalmodel. Gegenereerde teksten worden getoetst aan de onderliggende cijfers.",
        ],
      },
      {
        h: "2. Geen beleggings-, juridisch of fiscaal advies",
        p: [
          "Previews, dossiers en screening-updates zijn informatief en analytisch. Het zijn geen beleggings-, juridisch, fiscaal of boekhoudkundig advies, en evenmin een aanbod of aanbeveling om een onderneming te kopen, verkopen of waarderen. Jaarrekeningen zijn historisch en kunnen onvolledig, verkort of verouderd zijn. Je blijft zelf verantwoordelijk voor je due diligence en je beslissingen.",
        ],
      },
      {
        h: "3. Prijzen en betaling",
        p: [
          "IC-dossier: €29 eenmalig, exclusief btw. Wekelijkse Sector Screening: €49 per maand, exclusief btw. Maatwerk Screening: €299 per maand, exclusief btw. Prijzen staan in euro en worden via Stripe aangerekend. Het verschuldigde bedrag wordt altijd server-side bepaald en vóór betaling bevestigd.",
          "Abonnementen worden maandelijks verlengd tot ze worden opgezegd. Je kan op elk moment opzeggen met ingang van de volgende verlenging; je ontvangt een opzeggings- of beheerlink bij elk abonnement.",
        ],
      },
      {
        h: "4. Herroepingsrecht en onmiddellijke levering",
        p: [
          "Consumenten hebben een herroepingsrecht van 14 dagen bij overeenkomsten op afstand. Voor het digitale IC-dossier, dat onmiddellijk wordt geleverd, vraag je uitdrukkelijk onmiddellijke levering en aanvaard je dat je het herroepingsrecht verliest zodra het dossier is geleverd. Je bevestigt dit vóór betaling met het verplichte vakje voor afstand van het herroepingsrecht.",
          "Voor de radar-abonnementen kan je binnen 14 dagen herroepen, tenzij de dienst met jouw voorafgaande uitdrukkelijke toestemming is gestart.",
        ],
      },
      {
        h: "5. Beschikbaarheid, fouten en aansprakelijkheid",
        p: [
          "We streven naar betrouwbare beschikbaarheid maar kunnen geen ononderbroken toegang tot openbare bronnen of externe leveranciers garanderen. Als een betaald dossier door een technische fout niet kan worden aangemaakt, wordt het als mislukt gemarkeerd, word je verwittigd en heb je recht op een nieuwe poging of terugbetaling.",
          "Voor zover het Belgisch recht dat toelaat, is onze aansprakelijkheid voor indirecte schade of gevolgschade uitgesloten. Niets in deze voorwaarden beperkt rechten die consumenten niet wettelijk kunnen afzien.",
        ],
      },
      {
        h: "6. Toegestaan gebruik",
        p: [
          "Je mag de dienst niet scrapen, previews of dossiers niet doorverkopen, daglimieten niet omzeilen en de dienst niet gebruiken voor onwettige doeleinden. Bij misbruik kunnen we de toegang blokkeren.",
        ],
      },
      {
        h: "7. Exploitant en toepasselijk recht",
        p: [
          entity || "De exploitant wordt vermeld in de voettekst van deze website.",
          `Vragen over bestellingen of deze voorwaarden: ${email}.`,
          "Het Belgisch recht is van toepassing. Consumenten kunnen hun vordering brengen voor de bevoegde rechtbank van hun woonplaats. Voor consumentengeschillen staat de Belgische Consumentenombudsdienst ter beschikking.",
        ],
      },
    ],
  };
}
