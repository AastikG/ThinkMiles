"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { agentQuery, agentWhatIf, orchestrateQuery, ragQuery } from "@/lib/api";
import type {
  CardKey,
  CabinValue,
  ChatMsg,
  ConvStep,
  ExplainOptimization,
  OptimizeResultItem,
  RAGSource,
  TravelData,
} from "@/lib/thinkmiles";
import {
  CABIN_OPTIONS,
  CARD_LABELS,
  CARD_POINTS_LABEL,
  CARD_PROGRAM_MAP,
} from "@/lib/thinkmiles";

// ---------------------------------------------------------------------------
// Airport name → IATA code lookup
// ---------------------------------------------------------------------------

const AIRPORT_NAME_MAP: Record<string, string> = {
  // United States — major hubs
  "new york": "JFK", "new york city": "JFK", "nyc": "JFK", "jfk": "JFK",
  "laguardia": "LGA", "la guardia": "LGA",
  "newark": "EWR",
  "los angeles": "LAX", "la": "LAX",
  "chicago": "ORD", "chicago ohare": "ORD", "ohare": "ORD", "o'hare": "ORD",
  "midway": "MDW",
  "san francisco": "SFO",
  "dallas": "DFW", "dallas fort worth": "DFW", "dfw": "DFW",
  "miami": "MIA",
  "boston": "BOS",
  "seattle": "SEA",
  "denver": "DEN",
  "atlanta": "ATL",
  "philadelphia": "PHL", "philly": "PHL",
  "houston": "IAH", "houston hobby": "HOU",
  "phoenix": "PHX",
  "las vegas": "LAS", "vegas": "LAS",
  "washington": "DCA", "washington dc": "DCA", "dc": "DCA",
  "dulles": "IAD",
  "minneapolis": "MSP",
  "detroit": "DTW",
  "orlando": "MCO",
  "charlotte": "CLT",
  "portland": "PDX",
  "salt lake city": "SLC", "slc": "SLC",
  "baltimore": "BWI",
  "honolulu": "HNL", "hawaii": "HNL",
  "san diego": "SAN",
  "tampa": "TPA",
  "nashville": "BNA",
  "austin": "AUS",
  "fort lauderdale": "FLL",
  "pittsburgh": "PIT",
  "cleveland": "CLE",
  "kansas city": "MCI",
  "st louis": "STL", "saint louis": "STL",
  "new orleans": "MSY",
  "memphis": "MEM",
  "raleigh": "RDU",
  "indianapolis": "IND",
  "columbus": "CMH",
  "sacramento": "SMF",
  "albuquerque": "ABQ",
  "anchorage": "ANC",
  "san jose": "SJC",
  "oakland": "OAK",
  // United States — secondary & regional
  "hartford": "BDL", "springfield ma": "BDL",
  "providence": "PVD",
  "albany": "ALB",
  "buffalo": "BUF",
  "rochester": "ROC",
  "syracuse": "SYR",
  "richmond": "RIC",
  "norfolk": "ORF",
  "greensboro": "GSO",
  "charleston sc": "CHS", "charleston south carolina": "CHS",
  "savannah": "SAV",
  "jacksonville": "JAX",
  "birmingham al": "BHM",
  "little rock": "LIT",
  "oklahoma city": "OKC",
  "tulsa": "TUL",
  "el paso": "ELP",
  "san antonio": "SAT",
  "lubbock": "LBB",
  "corpus christi": "CRP",
  "boise": "BOI",
  "spokane": "GEG",
  "fresno": "FAT",
  "long beach": "LGB",
  "ontario ca": "ONT",
  "palm springs": "PSP",
  "tucson": "TUS",
  "reno": "RNO",
  "sparks": "RNO",
  "des moines": "DSM",
  "madison": "MSN",
  "milwaukee": "MKE",
  "grand rapids": "GRR",
  "omaha": "OMA",
  "wichita": "ICT",
  "louisville": "SDF",
  "knoxville": "TYS",
  "chattanooga": "CHA",
  "huntsville": "HSV",
  "greenville sc": "GSP",
  "pensacola": "PNS",
  "tallahassee": "TLH",
  "fort myers": "RSW",
  "sarasota": "SRQ",
  "west palm beach": "PBI", "palm beach": "PBI",
  "daytona beach": "DAB",
  "myrtle beach": "MYR",
  "bozeman": "BZN",
  "jackson hole": "JAC",
  "billings": "BIL",
  "fargo": "FAR",
  "sioux falls": "FSD",
  "rapid city": "RAP",
  "duluth": "DLH",
  "green bay": "GRB",
  "dayton": "DAY",
  "lexington": "LEX",
  "eugene": "EUG",
  "medford": "MFR",
  "santa barbara": "SBA",
  "monterey": "MRY",
  "burbank": "BUR",
  "maui": "OGG", "kahului": "OGG",
  "kona": "KOA",
  "kauai": "LIH", "lihue": "LIH",
  "fairbanks": "FAI",
  "juneau": "JNU",
  // United Kingdom
  "london": "LHR", "london heathrow": "LHR", "heathrow": "LHR",
  "london gatwick": "LGW", "gatwick": "LGW",
  "london city": "LCY",
  "london stansted": "STN", "stansted": "STN",
  "manchester": "MAN",
  "edinburgh": "EDI",
  "glasgow": "GLA",
  "birmingham": "BHX",
  // Europe
  "paris": "CDG", "charles de gaulle": "CDG",
  "paris orly": "ORY", "orly": "ORY",
  "amsterdam": "AMS",
  "frankfurt": "FRA",
  "munich": "MUC",
  "dusseldorf": "DUS", "düsseldorf": "DUS",
  "hamburg": "HAM",
  "cologne": "CGN",
  "stuttgart": "STR",
  "berlin": "BER",
  "madrid": "MAD",
  "barcelona": "BCN",
  "seville": "SVQ",
  "malaga": "AGP",
  "valencia": "VLC",
  "rome": "FCO", "fiumicino": "FCO",
  "milan": "MXP", "milan malpensa": "MXP",
  "venice": "VCE",
  "florence": "FLR",
  "naples": "NAP",
  "milan linate": "LIN",
  "zurich": "ZRH",
  "geneva": "GVA",
  "basel": "BSL",
  "vienna": "VIE",
  "brussels": "BRU",
  "amsterdam schiphol": "AMS",
  "copenhagen": "CPH",
  "stockholm": "ARN",
  "oslo": "OSL",
  "helsinki": "HEL",
  "lisbon": "LIS",
  "porto": "OPO",
  "athens": "ATH",
  "thessaloniki": "SKG",
  "istanbul": "IST",
  "ankara": "ESB",
  "prague": "PRG",
  "warsaw": "WAW",
  "krakow": "KRK",
  "budapest": "BUD",
  "bucharest": "OTP",
  "sofia": "SOF",
  "riga": "RIX",
  "tallinn": "TLL",
  "vilnius": "VNO",
  "dubrovnik": "DBV",
  "split": "SPU",
  "zagreb": "ZAG",
  "nice": "NCE",
  "lyon": "LYS",
  "marseille": "MRS",
  "palma": "PMI", "mallorca": "PMI",
  "ibiza": "IBZ",
  "tenerife": "TFS",
  "gran canaria": "LPA",
  "reykjavik": "KEF", "iceland": "KEF",
  "luxembourg": "LUX",
  "malta": "MLA",
  "sarajevo": "SJJ",
  "belgrade": "BEG",
  "skopje": "SKP",
  "tirana": "TIA",
  "chisinau": "KIV",
  "minsk": "MSQ",
  "lviv": "LWO",
  "kyiv": "KBP", "kiev": "KBP",
  "odessa": "ODS",
  "tbilisi": "TBS",
  "baku": "GYD",
  "yerevan": "EVN",
  // Russia
  "moscow": "SVO", "moscow sheremetyevo": "SVO",
  "moscow domodedovo": "DME",
  "moscow vnukovo": "VKO",
  "st petersburg": "LED", "saint petersburg": "LED",
  "novosibirsk": "OVB",
  "yekaterinburg": "SVX", "ekaterinburg": "SVX",
  "vladivostok": "VVO",
  "kazan": "KZN",
  "sochi": "AER",
  "krasnodar": "KRR",
  "rostov": "ROV",
  "samara": "KUF",
  "ufa": "UFA",
  "perm": "PEE",
  "chelyabinsk": "CEK",
  "omsk": "OMS",
  "krasnoyarsk": "KJA",
  "irkutsk": "IKT",
  "khabarovsk": "KHV",
  "murmansk": "MMK",
  "arkhangelsk": "ARH",
  // Middle East
  "dubai": "DXB",
  "abu dhabi": "AUH",
  "doha": "DOH",
  "riyadh": "RUH",
  "jeddah": "JED",
  "medina": "MED",
  "muscat": "MCT",
  "bahrain": "BAH",
  "manama": "BAH",
  "sharjah": "SHJ",
  "tel aviv": "TLV",
  "beirut": "BEY",
  "amman": "AMM",
  "kuwait": "KWI",
  "kuwait city": "KWI",
  // Asia
  // Japan
  "tokyo": "NRT", "narita": "NRT",
  "haneda": "HND",
  "osaka": "KIX", "kansai": "KIX",
  "osaka itami": "ITM",
  "nagoya": "NGO",
  "sapporo": "CTS", "chitose": "CTS",
  "fukuoka": "FUK",
  "okinawa": "OKA", "naha": "OKA",
  "hiroshima": "HIJ",
  "sendai": "SDJ",
  "kagoshima": "KOJ",
  "niigata": "KIJ",
  "toyama": "TOY",
  "komatsu": "KMQ",
  "takamatsu": "TAK",
  "matsuyama": "MYJ",
  "nagasaki": "NGS",
  "kumamoto": "KMJ",
  "oita": "OIT",
  "miyazaki": "KMI",
  // China
  "beijing": "PEK", "beijing capital": "PEK",
  "beijing daxing": "PKX",
  "shanghai": "PVG", "shanghai pudong": "PVG",
  "shanghai hongqiao": "SHA",
  "guangzhou": "CAN",
  "shenzhen": "SZX",
  "chengdu": "CTU",
  "chongqing": "CKG",
  "xian": "XIY", "xi'an": "XIY",
  "hangzhou": "HGH",
  "nanjing": "NKG",
  "qingdao": "TAO",
  "wuhan": "WUH",
  "kunming": "KMG",
  "urumqi": "URC",
  "xiamen": "XMN",
  "fuzhou": "FOC",
  "tianjin": "TSN",
  "harbin": "HRB",
  "dalian": "DLC",
  "shenyang": "SHE",
  "zhengzhou": "CGO",
  "changsha": "CSX",
  "changchun": "CGQ",
  "nanning": "NNG",
  "guiyang": "KWE",
  "lanzhou": "LHW",
  "hefei": "HFE",
  "nanchang": "KHN",
  "shijiazhuang": "SJW",
  "taiyuan": "TYN",
  "haikou": "HAK",
  "sanya": "SYX",
  "lhasa": "LXA",
  "guilin": "KWL",
  "wenzhou": "WNZ",
  "ningbo": "NGB",
  // Korea
  "seoul": "ICN", "incheon": "ICN",
  "gimpo": "GMP",
  "busan": "PUS",
  "jeju": "CJU",
  "daegu": "TAE",
  // Taiwan
  "taipei": "TPE",
  "kaohsiung": "KHH",
  "taichung": "RMQ",
  // Hong Kong & Macau
  "hong kong": "HKG",
  "macau": "MFM",
  "delhi": "DEL", "new delhi": "DEL",
  "mumbai": "BOM", "bombay": "BOM",
  "bangalore": "BLR", "bengaluru": "BLR",
  "chennai": "MAA", "madras": "MAA",
  "kolkata": "CCU", "calcutta": "CCU",
  "hyderabad": "HYD",
  "pune": "PNQ",
  "ahmedabad": "AMD",
  "goa": "GOI", "dabolim": "GOI",
  "kochi": "COK", "cochin": "COK",
  "jaipur": "JAI",
  "lucknow": "LKO",
  "amritsar": "ATQ",
  "guwahati": "GAU",
  "nagpur": "NAG",
  "bhubaneswar": "BBI",
  "thiruvananthapuram": "TRV", "trivandrum": "TRV",
  "coimbatore": "CJB",
  "visakhapatnam": "VTZ", "vizag": "VTZ",
  "vadodara": "BDQ", "baroda": "BDQ",
  "patna": "PAT",
  "ranchi": "IXR",
  "indore": "IDR",
  "bhopal": "BHO",
  "mangalore": "IXE",
  "srinagar": "SXR",
  "leh": "IXL",
  "chandigarh": "IXC",
  "varanasi": "VNS",
  "raipur": "RPR",
  "dehradun": "DED",
  "jabalpur": "JLR",
  "kozhikode": "CCJ", "calicut": "CCJ",
  "madurai": "IXM",
  "tiruchirapalli": "TRZ", "trichy": "TRZ",
  "agartala": "IXA",
  "imphal": "IMF",
  "port blair": "IXZ",
  "jammu": "IXJ",
  "colombo": "CMB",
  "karachi": "KHI",
  "lahore": "LHE",
  "islamabad": "ISB",
  "dhaka": "DAC",
  "kathmandu": "KTM",
  "yangon": "RGN", "rangoon": "RGN",
  "bali": "DPS", "denpasar": "DPS",
  "jakarta": "CGK",
  "surabaya": "SUB",
  "manila": "MNL",
  "cebu": "CEB",
  "ho chi minh": "SGN", "saigon": "SGN",
  "hanoi": "HAN",
  "da nang": "DAD",
  "phnom penh": "PNH",
  "phuket": "HKT",
  "chiang mai": "CNX",
  "penang": "PEN",
  "kota kinabalu": "BKI",
  "ulaanbaatar": "ULN",
  "tashkent": "TAS",
  "almaty": "ALA",
  // Oceania
  "sydney": "SYD",
  "melbourne": "MEL",
  "brisbane": "BNE",
  "perth": "PER",
  "auckland": "AKL",
  "christchurch": "CHC",
  "wellington": "WLG",
  "fiji": "NAN", "nadi": "NAN",
  // Americas
  "toronto": "YYZ",
  "vancouver": "YVR",
  "montreal": "YUL",
  "calgary": "YYC",
  "edmonton": "YEG",
  "ottawa": "YOW",
  "winnipeg": "YWG",
  "mexico city": "MEX",
  "cancun": "CUN",
  "guadalajara": "GDL",
  "monterrey": "MTY",
  "panama city": "PTY",
  "bogota": "BOG",
  "medellin": "MDE",
  "cali": "CLO",
  "cartagena": "CTG",
  "lima": "LIM",
  "santiago": "SCL",
  "sao paulo": "GRU",
  "rio de janeiro": "GIG", "rio": "GIG",
  "brasilia": "BSB",
  "buenos aires": "EZE",
  "montevideo": "MVD",
  "asuncion": "ASU",
  "la paz": "LPB",
  "quito": "UIO",
  "guayaquil": "GYE",
  "caracas": "CCS",
  "havana": "HAV",
  "nassau": "NAS",
  "san jose costa rica": "SJO",
  "guatemala city": "GUA",
  "santo domingo": "SDQ",
  // Africa
  "cairo": "CAI",
  "johannesburg": "JNB",
  "cape town": "CPT",
  "durban": "DUR",
  "nairobi": "NBO",
  "lagos": "LOS",
  "abuja": "ABV",
  "accra": "ACC",
  "addis ababa": "ADD",
  "casablanca": "CMN",
  "tunis": "TUN",
  "dakar": "DKR",
  "dar es salaam": "DAR",
  "entebbe": "EBB", "kampala": "EBB",
  "kigali": "KGL",
  "lusaka": "LUN",
  "harare": "HRE",
  "maputo": "MPM",
  "douala": "DLA",
  "abidjan": "ABJ",
  "algiers": "ALG",
  "tripoli": "TIP",
  "khartoum": "KRT",
};

/**
 * Resolve user input to an IATA code.
 * Accepts 3-letter codes directly, or looks up city/airport names.
 * Returns { code, label } where label is the display string.
 */
function resolveAirport(input: string): { code: string; label: string } | null {
  const trimmed = input.trim();
  const upper = trimmed.toUpperCase();

  // Direct IATA code (2–4 letters)
  if (/^[A-Z]{2,4}$/.test(upper)) {
    return { code: upper, label: upper };
  }

  // Try name lookup (case-insensitive)
  const lower = trimmed.toLowerCase().replace(/[^a-z\s']/g, "").trim();
  const mapped = AIRPORT_NAME_MAP[lower];
  if (mapped) {
    // Capitalize the input nicely for display
    const displayName = trimmed.replace(/\b\w/g, (c) => c.toUpperCase());
    return { code: mapped, label: `${displayName} (${mapped})` };
  }

  return null;
}

// ---------------------------------------------------------------------------
// Greeting intent parser
// ---------------------------------------------------------------------------

type ParsedIntent = {
  origin: ReturnType<typeof resolveAirport>;
  destination: ReturnType<typeof resolveAirport>;
  cabin: CabinValue | null;
};

/**
 * Try to resolve the first airport found in the given text by testing
 * progressively shorter word sequences (4 → 1 words).
 * Returns null if nothing resolves.
 */
function tryResolveWords(text: string): ReturnType<typeof resolveAirport> | null {
  // Strip trailing punctuation / prepositions that follow the location name
  const clean = text.trim().replace(/[.,!?].*$/, "").trim();
  const words = clean.split(/\s+/);
  const SKIP = new Set(["any", "anywhere", "some", "a", "an", "the", "best", "another", "different"]);
  for (let len = Math.min(4, words.length); len >= 1; len--) {
    const candidate = words.slice(0, len).join(" ");
    if (SKIP.has(candidate.toLowerCase())) continue;
    const r = resolveAirport(candidate);
    if (r) return r;
  }
  return null;
}

/**
 * Parse a free-text message for travel intent.
 * Handles patterns like:
 *   "from New York to London in business"
 *   "JFK to LHR"
 *   "best flights from Chicago to Tokyo in economy class"
 *   "flights from New York to any destination"
 *   "to Dubai from London"
 */
function parseGreetingIntent(text: string): ParsedIntent {
  const lower = text.toLowerCase();
  const result: ParsedIntent = { origin: null, destination: null, cabin: null };

  // ── Cabin detection ────────────────────────────────────────────────────────
  if (/\bfirst[- ]?class\b/.test(lower)) result.cabin = "first";
  else if (/\bpremium[- ]?economy\b/.test(lower)) result.cabin = "premium_economy";
  else if (/\bbusiness[- ]?class\b|\bin business\b|\bbusiness\b/.test(lower)) result.cabin = "business";
  else if (/\beconomy[- ]?class\b|\bin economy\b|\beconomy\b/.test(lower)) result.cabin = "economy";

  // ── Origin: after keyword "from" ───────────────────────────────────────────
  const fromMatch = lower.match(/\bfrom\s+/);
  if (fromMatch && fromMatch.index !== undefined) {
    const afterFrom = text.slice(fromMatch.index + fromMatch[0].length);
    result.origin = tryResolveWords(afterFrom);

    // Destination: after " to " that follows "from"
    const fromSection = lower.slice(fromMatch.index);
    const toInFromSection = fromSection.match(/\s+to\s+/);
    if (toInFromSection && toInFromSection.index !== undefined) {
      const afterTo = text.slice(
        fromMatch.index + toInFromSection.index + toInFromSection[0].length,
      );
      result.destination = tryResolveWords(afterTo);
    }
  }

  // ── Fallback: "X to Y" without a "from" keyword ───────────────────────────
  if (!result.origin && !result.destination) {
    const toMatch = lower.match(/\bto\s+/);
    if (toMatch && toMatch.index !== undefined) {
      // Try to resolve the text BEFORE "to" as the origin
      const beforeTo = text.slice(0, toMatch.index).trim();
      result.origin = tryResolveWords(beforeTo);

      // Text AFTER "to" is the destination
      const afterTo = text.slice(toMatch.index + toMatch[0].length);
      result.destination = tryResolveWords(afterTo);
    }
  }

  // ── "to [dest] from [origin]" — reversed order ────────────────────────────
  if (result.origin && !result.destination) {
    // Already have origin from "from X", look for "to Y" anywhere before "from"
    const fromIdx = lower.search(/\bfrom\b/);
    const toBeforeFrom = lower.slice(0, fromIdx).match(/\bto\s+/);
    if (toBeforeFrom && toBeforeFrom.index !== undefined) {
      const afterTo = text.slice(toBeforeFrom.index + toBeforeFrom[0].length, fromIdx);
      result.destination = tryResolveWords(afterTo);
    }
  }

  return result;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const ALL_CARDS: CardKey[] = ["amex", "chase", "citi"];

function makeId() {
  return Math.random().toString(36).slice(2);
}

function botMsg(text: string, kind: ChatMsg["kind"] = "text"): ChatMsg {
  return { id: makeId(), role: "bot", kind, text };
}

function userMsg(text: string): ChatMsg {
  return { id: makeId(), role: "user", kind: "text", text };
}

function formatPoints(n: number) {
  return n.toLocaleString();
}

function nextMilesStep(selectedCards: CardKey[], miles: Partial<Record<CardKey, number>>): ConvStep {
  for (const card of selectedCards) {
    if (miles[card] === undefined) {
      const map: Record<CardKey, ConvStep> = {
        amex: "collect_miles_amex",
        chase: "collect_miles_chase",
        citi: "collect_miles_citi",
      };
      return map[card];
    }
  }
  return "searching";
}

function cabinLabel(v: string) {
  return CABIN_OPTIONS.find((o) => o.value === v)?.label ?? v;
}

function parsePositiveInt(text: string): number | null {
  const cleaned = text.replace(/[,_\s]/g, "");
  const n = parseInt(cleaned, 10);
  if (isNaN(n) || n < 0) return null;
  return n;
}

/** One-line summary of saved card balances, e.g. "Amex: 60,000 · Chase: 40,000" */
function buildCardSummary(t: TravelData): string {
  if (t.selectedCards.length === 0) return "";
  return t.selectedCards
    .map((c) => `${CARD_LABELS[c]}: ${formatPoints(t.miles[c] ?? 0)} pts`)
    .join(" · ");
}

/** Phrases that signal the user wants to search a completely different route */
const NEW_SEARCH_PHRASES = [
  "new search", "different route", "different destination", "different location",
  "search again", "try another", "try a different", "change route", "change destination",
  "new route", "another route", "another destination", "another location",
  "start over", "start again", "reset",
];

function wantsNewSearch(text: string): boolean {
  const lower = text.toLowerCase();
  return NEW_SEARCH_PHRASES.some((p) => lower.includes(p));
}

/** Returns true if the text looks like a date the user intends as a return date */
function looksLikeADate(text: string): boolean {
  const t = text.trim().toLowerCase();
  const months = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
  if (months.some((m) => t.includes(m))) return true;
  if (/\d{1,2}[\/\-.]\d{1,2}[\/\-.]\d{2,4}/.test(t)) return true;
  if (/\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2}/.test(t)) return true;
  return false;
}

/** Phrases that signal the user wants to see additional results */
const MORE_RESULTS_PHRASES = [
  "show more", "more flights", "more options", "see more",
  "show all", "give me more", "more results", "show me more",
  "load more", "more please", "next page", "other options",
];

function wantsMoreResults(text: string): boolean {
  const lower = text.toLowerCase();
  return MORE_RESULTS_PHRASES.some((p) => lower.includes(p));
}

/** What-if scenarios → /agent/what-if (cabin changes, card restrictions, comparisons) */
function isWhatIfQuery(text: string): boolean {
  const lower = text.toLowerCase();
  return (
    /\b(only|just)\s+(amex|chase|citi)\b/.test(lower) ||
    /\b(amex|chase|citi)\s+only\b/.test(lower) ||
    /\buse only\b/.test(lower) ||
    /\b(amex|chase|citi)\s+(vs|versus|and|or|against)\s+(amex|chase|citi)\b/.test(lower) ||
    /\bcompare\s+(amex|chase|citi)\b/.test(lower) ||
    /\b(show|try|switch|change|book|want|see)\s+(me\s+)?(business|economy|first|premium)\b/.test(lower) ||
    /\b(business|economy|first class|premium economy)\s+instead\b/.test(lower) ||
    /\binstead.*\b(business|economy|first|premium)\b/.test(lower) ||
    /\b(lowest points|best value|cheapest points)\b/.test(lower) ||
    /\baffordable only\b/.test(lower) ||
    /\bones (i|we) can afford\b/.test(lower)
  );
}

/** Explanation queries → /agent/query */
function isExplainQuery(text: string): boolean {
  return /\b(why|explain|reason|because|how does|tell me more|break.*down|walk.*through)\b/i.test(text);
}

/** Points gap queries → computed client-side from existing results */
function isPointsGapQuery(text: string): boolean {
  return (
    /how many more points/i.test(text) ||
    /points do i need/i.test(text) ||
    /points.*short/i.test(text) ||
    /how much more.*point/i.test(text) ||
    /points.*away/i.test(text) ||
    /need more points/i.test(text) ||
    /points.*gap/i.test(text)
  );
}

function computePointsGapAnswer(results: OptimizeResultItem[]): string {
  if (!results || results.length === 0) {
    return "I don't have search results to check. Please run a search first.";
  }
  const affordable = results.filter((r) => r.affordable);
  if (affordable.length > 0) {
    const top = affordable[0];
    return (
      `Good news — you already have enough points for ${affordable.length} option${affordable.length > 1 ? "s" : ""}!\n\n` +
      `The cheapest affordable option is ${top.airline_program} via ${top.card_program}: ` +
      `${formatPoints(top.required_source_points)} pts required, you have ${formatPoints(top.available_points)} pts. ✓`
    );
  }
  const sorted = [...results].sort(
    (a, b) =>
      a.required_source_points - a.available_points - (b.required_source_points - b.available_points),
  );
  const closest = sorted[0];
  const gap = closest.required_source_points - closest.available_points;
  return (
    `Here's your points gap for the closest option:\n\n` +
    `• Option: ${closest.airline_program} via ${closest.card_program}\n` +
    `• Required: ${formatPoints(closest.required_source_points)} pts\n` +
    `• You have: ${formatPoints(closest.available_points)} pts\n` +
    `• Shortfall: ${formatPoints(gap)} more points needed\n\n` +
    `Tip: Economy class options or a different airline may fit your current balance — say "show economy" to check.`
  );
}

// ---------------------------------------------------------------------------
// Components
// ---------------------------------------------------------------------------

function RagContent({ text, sources }: { text: string; sources?: RAGSource[] }) {
  const topSources = (sources ?? []).slice(0, 3);
  return (
    <div className="space-y-2">
      <div className="rounded-lg bg-violet-50 border border-violet-100 px-2.5 py-1 inline-flex items-center gap-1.5 mb-1">
        <span className="text-[10px] font-semibold text-violet-600 uppercase tracking-wide">Knowledge</span>
      </div>
      <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{text}</p>
      {topSources.length > 0 && (
        <details className="group mt-1">
          <summary className="cursor-pointer text-[11px] text-violet-500 hover:text-violet-400 select-none">
            View sources ({topSources.length}) ↓
          </summary>
          <div className="mt-2 space-y-1.5">
            {topSources.map((s, i) => (
              <div key={i} className="rounded-lg bg-slate-50 border border-slate-100 px-3 py-2">
                <div className="text-[9px] text-slate-400 uppercase mb-0.5">
                  {s.metadata.type?.replace("_", " ") ?? "source"} · {(s.score * 100).toFixed(0)}% match
                </div>
                <p className="text-[11px] text-slate-600 leading-relaxed line-clamp-2">{s.text}</p>
              </div>
            ))}
          </div>
        </details>
      )}
    </div>
  );
}

function BotBubble({ msg }: { msg: ChatMsg }) {
  if (msg.kind === "agent-trace") {
    return (
      <div className="flex items-center gap-2 pl-11 py-0.5">
        <div className="flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1">
          <span className="text-[9px] text-slate-400">⚡</span>
          <span className="text-[10px] text-slate-400 font-medium">{msg.text}</span>
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-3">
      <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-blue-600 text-sm shadow">
        ✈
      </div>
      <div className="max-w-[85%]">
        <div className="rounded-2xl rounded-tl-sm bg-white px-4 py-3 text-sm leading-relaxed text-slate-800 shadow-sm ring-1 ring-slate-100">
          {msg.kind === "results" && msg.items ? (
            <ResultsContent items={msg.items} explanation={msg.explanation ?? null} rankOffset={msg.rankOffset ?? 0} />
          ) : msg.kind === "rag" ? (
            <RagContent text={msg.text} sources={msg.sources} />
          ) : (
            <span className="whitespace-pre-wrap">{msg.text}</span>
          )}
        </div>
        <div className="mt-1 pl-1 text-[10px] text-slate-400">ThinkMiles AI</div>
      </div>
    </div>
  );
}

function UserBubble({ msg }: { msg: ChatMsg }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[80%]">
        <div className="rounded-2xl rounded-tr-sm bg-blue-600 px-4 py-3 text-sm leading-relaxed text-white shadow">
          <span className="whitespace-pre-wrap">{msg.text}</span>
        </div>
      </div>
    </div>
  );
}

function ResultsContent({
  items,
  explanation,
  rankOffset = 0,
}: {
  items: OptimizeResultItem[];
  explanation: ExplainOptimization | null;
  rankOffset?: number;
}) {
  const affordable = items.filter((i) => i.affordable);
  const noResults = items.length === 0;

  if (noResults) {
    return (
      <div>
        <p className="font-semibold text-slate-700 mb-2">No results found</p>
        <p className="text-slate-500 text-xs">
          No award flights were found for this route and cabin class. Try a different route or cabin,
          or check that your airport codes are correct (e.g. JFK, LHR, LAX).
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {explanation?.best_option_summary && (
        <div className="rounded-xl bg-blue-50 border border-blue-100 p-3 text-xs text-blue-900 leading-relaxed">
          {explanation.best_option_summary}
        </div>
      )}
      <div>
        <p className="text-xs font-semibold text-slate-500 mb-2 uppercase tracking-wide">
          {rankOffset === 0
            ? affordable.length > 0
              ? `Top ${items.length} option${items.length > 1 ? "s" : ""} (${affordable.length} affordable)`
              : `Top ${items.length} option${items.length > 1 ? "s" : ""} (none affordable with current balance)`
            : `Results #${rankOffset + 1}–${rankOffset + items.length}`}
        </p>
        <div className="space-y-2">
          {items.map((r, idx) => (
            <ResultCard key={`${r.card_program}-${r.airline_program}-${rankOffset + idx}`} rank={rankOffset + idx + 1} item={r} />
          ))}
        </div>
      </div>
      {explanation && (
        <details className="group">
          <summary className="cursor-pointer text-xs text-blue-600 hover:text-blue-500 select-none">
            Why this recommendation? ↓
          </summary>
          <div className="mt-2 space-y-1.5 text-xs text-slate-600 leading-relaxed">
            {explanation.why_it_was_chosen && (
              <p><span className="font-semibold">Why: </span>{explanation.why_it_was_chosen}</p>
            )}
            {explanation.tradeoffs && (
              <p><span className="font-semibold">Tradeoffs: </span>{explanation.tradeoffs}</p>
            )}
            {explanation.transfer_path_summary && (
              <p><span className="font-semibold">Transfer path: </span>{explanation.transfer_path_summary}</p>
            )}
            {explanation.backup_option && explanation.backup_option !== "None." && (
              <p><span className="font-semibold">Backup: </span>{explanation.backup_option}</p>
            )}
          </div>
        </details>
      )}
    </div>
  );
}

function ResultCard({ rank, item }: { rank: number; item: OptimizeResultItem }) {
  const cpp = (item.cents_per_point * 100).toFixed(2);
  const cashVal =
    item.estimated_cash_price_usd != null
      ? `$${item.estimated_cash_price_usd.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
      : "N/A";

  return (
    <div
      className={[
        "rounded-xl border p-3 text-xs",
        item.affordable ? "border-emerald-200 bg-emerald-50" : "border-slate-200 bg-slate-50",
      ].join(" ")}
    >
      <div className="flex items-start justify-between gap-2 mb-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span
              className={[
                "shrink-0 rounded-full w-5 h-5 flex items-center justify-center text-[10px] font-bold",
                rank === 1 ? "bg-amber-400 text-white" : "bg-slate-300 text-slate-700",
              ].join(" ")}
            >
              {rank}
            </span>
            <span className="font-semibold text-slate-800 truncate">
              {item.airline_program || item.airline_name || "Unknown"}
            </span>
          </div>
          <div className="mt-0.5 text-slate-500 pl-6">
            via {item.card_program} · ratio {item.transfer_ratio || "1:1"}
          </div>
        </div>
        <span
          className={[
            "shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold",
            item.affordable ? "bg-emerald-600 text-white" : "bg-slate-300 text-slate-600",
          ].join(" ")}
        >
          {item.affordable ? "Affordable ✓" : "Need more pts"}
        </span>
      </div>
      <div className="grid grid-cols-4 gap-1.5 pl-1">
        <Stat label="Required" value={formatPoints(item.required_source_points) + " pts"} />
        <Stat label="You have" value={formatPoints(item.available_points) + " pts"} highlight={item.affordable} />
        <Stat label="Cash val" value={cashVal} />
        <Stat label="¢ / pt" value={`${cpp}¢`} />
      </div>
      {item.seats_available != null && item.seats_available <= 3 && (
        <div className="mt-1.5 pl-1 text-[10px] text-amber-600 font-medium">
          Only {item.seats_available} seat{item.seats_available !== 1 ? "s" : ""} left!
        </div>
      )}
    </div>
  );
}

function Stat({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className="rounded-lg bg-white border border-slate-100 p-1.5">
      <div className="text-[9px] text-slate-400 uppercase tracking-wide">{label}</div>
      <div
        className={[
          "font-semibold text-[11px]",
          highlight ? "text-emerald-700" : "text-slate-700",
        ].join(" ")}
      >
        {value}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Card selector
// ---------------------------------------------------------------------------

function CardSelector({
  selected,
  onChange,
  onConfirm,
}: {
  selected: CardKey[];
  onChange: (cards: CardKey[]) => void;
  onConfirm: () => void;
}) {
  const [noneSelected, setNoneSelected] = useState(false);

  function toggle(card: CardKey) {
    setNoneSelected(false);
    if (selected.includes(card)) {
      onChange(selected.filter((c) => c !== card));
    } else {
      onChange([...selected, card]);
    }
  }

  function selectNone() {
    setNoneSelected(true);
    onChange([]);
  }

  const canConfirm = selected.length > 0 || noneSelected;

  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-3">
      <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
        Select all that apply
      </p>
      <div className="grid grid-cols-1 gap-2">
        {ALL_CARDS.map((card) => {
          const isSelected = selected.includes(card);
          return (
            <button
              key={card}
              type="button"
              onClick={() => toggle(card)}
              className={[
                "flex items-center gap-3 rounded-xl border px-4 py-3 text-left transition-all",
                isSelected
                  ? "border-blue-500 bg-blue-50 text-blue-800"
                  : "border-slate-200 bg-white text-slate-700 hover:border-slate-300",
              ].join(" ")}
            >
              <div
                className={[
                  "flex h-5 w-5 shrink-0 items-center justify-center rounded border-2 text-xs",
                  isSelected ? "border-blue-500 bg-blue-500 text-white" : "border-slate-300",
                ].join(" ")}
              >
                {isSelected && "✓"}
              </div>
              <div>
                <div className="text-sm font-semibold">{CARD_LABELS[card]}</div>
                <div className="text-[11px] text-slate-400">{CARD_POINTS_LABEL[card]}</div>
              </div>
            </button>
          );
        })}
        <button
          type="button"
          onClick={selectNone}
          className={[
            "flex items-center gap-3 rounded-xl border px-4 py-3 text-left transition-all",
            noneSelected
              ? "border-slate-500 bg-slate-100 text-slate-800"
              : "border-slate-200 bg-white text-slate-500 hover:border-slate-300",
          ].join(" ")}
        >
          <div
            className={[
              "flex h-5 w-5 shrink-0 items-center justify-center rounded border-2 text-xs",
              noneSelected ? "border-slate-500 bg-slate-500 text-white" : "border-slate-300",
            ].join(" ")}
          >
            {noneSelected && "✓"}
          </div>
          <div>
            <div className="text-sm font-semibold">N/A — I don&apos;t have any of these</div>
            <div className="text-[11px] text-slate-400">Show options without optimization</div>
          </div>
        </button>
      </div>
      <button
        type="button"
        disabled={!canConfirm}
        onClick={onConfirm}
        className="w-full rounded-xl bg-blue-600 py-2.5 text-sm font-semibold text-white disabled:opacity-40 hover:bg-blue-500 transition-colors"
      >
        Continue →
      </button>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Cabin buttons
// ---------------------------------------------------------------------------

function CabinButtons({
  onSelect,
  currentCabin,
}: {
  onSelect: (v: CabinValue) => void;
  currentCabin?: string;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {/* "Keep current" shortcut shown only during a retry */}
      {currentCabin && (
        <button
          type="button"
          onClick={() => onSelect(currentCabin as CabinValue)}
          className="rounded-full border-2 border-blue-500 bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 transition-colors"
        >
          Keep {cabinLabel(currentCabin)} ✓
        </button>
      )}
      {CABIN_OPTIONS.filter((o) => o.value !== currentCabin).map((opt) => (
        <button
          key={opt.value}
          type="button"
          onClick={() => onSelect(opt.value)}
          className="rounded-full border border-blue-200 bg-blue-50 px-4 py-2 text-sm font-medium text-blue-700 hover:bg-blue-100 transition-colors"
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Date pickers
// ---------------------------------------------------------------------------

function DatePicker({ onSelect }: { onSelect: (formatted: string) => void }) {
  const [value, setValue] = useState("");

  const today = new Date().toISOString().split("T")[0];

  function confirm() {
    if (!value) return;
    const [year, month, day] = value.split("-").map(Number);
    const formatted = new Date(year, month - 1, day).toLocaleDateString("en-US", {
      month: "long",
      day: "numeric",
      year: "numeric",
    });
    onSelect(formatted);
  }

  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-3 max-w-xs">
      <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
        Pick a departure date
      </p>
      <input
        type="date"
        min={today}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        className="w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-400 focus:ring-1 focus:ring-blue-400"
      />
      <button
        type="button"
        disabled={!value}
        onClick={confirm}
        className="w-full rounded-xl bg-blue-600 py-2.5 text-sm font-semibold text-white disabled:opacity-40 hover:bg-blue-500 transition-colors"
      >
        Confirm Date →
      </button>
    </div>
  );
}

function ReturnDatePicker({ onSelect }: { onSelect: (formatted: string | null) => void }) {
  const [value, setValue] = useState("");

  const today = new Date().toISOString().split("T")[0];

  function confirm() {
    if (!value) return;
    const [year, month, day] = value.split("-").map(Number);
    const formatted = new Date(year, month - 1, day).toLocaleDateString("en-US", {
      month: "long",
      day: "numeric",
      year: "numeric",
    });
    onSelect(formatted);
  }

  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-3 max-w-xs">
      <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide">
        Return date (optional)
      </p>
      <input
        type="date"
        min={today}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        className="w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm text-slate-800 outline-none focus:border-blue-400 focus:ring-1 focus:ring-blue-400"
      />
      <div className="flex gap-2">
        <button
          type="button"
          disabled={!value}
          onClick={confirm}
          className="flex-1 rounded-xl bg-blue-600 py-2.5 text-sm font-semibold text-white disabled:opacity-40 hover:bg-blue-500 transition-colors"
        >
          Round Trip
        </button>
        <button
          type="button"
          onClick={() => onSelect(null)}
          className="flex-1 rounded-xl border border-slate-300 bg-white py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
        >
          One Way
        </button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

const INITIAL_TRAVEL: TravelData = {
  origin: "",
  destination: "",
  departDate: "",
  returnDate: "",
  cabin: "",
  selectedCards: [],
  miles: {},
};

export default function ChatPage() {
  const router = useRouter();
  const [username, setUsername] = useState("traveler");

  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [step, setStep] = useState<ConvStep>("greeting");
  const [travel, setTravel] = useState<TravelData>(INITIAL_TRAVEL);
  const [cardPickerCards, setCardPickerCards] = useState<CardKey[]>([]);

  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);

  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  // Prevents React Strict Mode from firing the greeting twice
  const initDone = useRef(false);
  // Stores all search results so the user can page through them with "show more"
  const allResultsRef = useRef<OptimizeResultItem[]>([]);
  const shownCountRef = useRef(0);

  useEffect(() => {
    if (listRef.current) {
      listRef.current.scrollTop = listRef.current.scrollHeight;
    }
  }, [messages]);

  // Persist chat state to localStorage whenever it changes
  useEffect(() => {
    if (messages.length === 0) return;
    try {
      localStorage.setItem("thinkmiles_messages", JSON.stringify(messages));
      localStorage.setItem("thinkmiles_step", step);
      localStorage.setItem("thinkmiles_travel", JSON.stringify(travel));
      localStorage.setItem("thinkmiles_results", JSON.stringify(allResultsRef.current));
      localStorage.setItem("thinkmiles_shown_count", String(shownCountRef.current));
    } catch {
      // Ignore storage errors (e.g. private browsing quota)
    }
  }, [messages, step, travel]);

  // Show greeting once on mount — restore history if available
  useEffect(() => {
    if (initDone.current) return;
    initDone.current = true;

    const name = localStorage.getItem("thinkmiles_user") || "traveler";
    setUsername(name);

    // Attempt to restore persisted session
    const savedMessages = localStorage.getItem("thinkmiles_messages");
    if (savedMessages) {
      try {
        const parsed: ChatMsg[] = JSON.parse(savedMessages);
        if (parsed.length > 0) {
          setMessages(parsed);
          // Restore step — clamp anything mid-flow or ambiguous to follow_up
          const savedStep = localStorage.getItem("thinkmiles_step") as ConvStep | null;
          const safeSteps: ConvStep[] = ["greeting", "follow_up", "collect_origin", "collect_destination"];
          setStep(savedStep && safeSteps.includes(savedStep) ? savedStep : "follow_up");
          // Restore travel data (card details, cabin, etc.)
          const savedTravel = localStorage.getItem("thinkmiles_travel");
          if (savedTravel) setTravel(JSON.parse(savedTravel));
          // Restore pagination state
          const savedResults = localStorage.getItem("thinkmiles_results");
          if (savedResults) allResultsRef.current = JSON.parse(savedResults);
          const savedCount = localStorage.getItem("thinkmiles_shown_count");
          if (savedCount) shownCountRef.current = parseInt(savedCount, 10);
          return;
        }
      } catch {
        // Ignore corrupt data
      }
    }

    // No history — show fresh greeting
    setMessages([
      botMsg(
        `Hello, ${name}! 👋 Welcome to ThinkMiles!\n\nI'm here to help you find the best award flights using your credit card reward points — so you can fly in style for a fraction of the cash price.\n\nWhenever you're ready, type anything and I'll walk you through it step by step.`,
      ),
    ]);
    setStep("greeting");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function addBot(text: string, kind: ChatMsg["kind"] = "text", extra?: Partial<ChatMsg>) {
    setMessages((prev) => [...prev, { ...botMsg(text, kind), ...extra }]);
  }

  function addUser(text: string) {
    setMessages((prev) => [...prev, userMsg(text)]);
  }

  // ---------------------------------------------------------------------------
  // Date selection handlers (calendar pickers bypass text input)
  // ---------------------------------------------------------------------------

  function handleDepartDateSelect(formatted: string) {
    addUser(formatted);
    setTravel((t) => ({ ...t, departDate: formatted }));
    addBot(
      `Noted — departing on ${formatted}.\n\nWill this be a round trip? Pick a return date below, or click "One Way":`,
    );
    setStep("collect_return_date");
  }

  function handleReturnDateSelect(formatted: string | null) {
    const isOneWay = formatted === null;
    addUser(isOneWay ? "One way" : formatted!);
    setTravel((t) => ({ ...t, returnDate: isOneWay ? "" : formatted! }));
    addBot(
      `${isOneWay ? "One-way trip — noted!" : `Return on ${formatted} — perfect!`}\n\nWhich cabin class would you prefer?`,
      "cabin-select",
    );
    setStep("collect_cabin");
  }

  // ---------------------------------------------------------------------------
  // handleSend — core state machine
  // ---------------------------------------------------------------------------

  const handleSend = useCallback(async () => {
    const text = input.trim();
    if (!text || busy) return;
    setInput("");

    // ---- Follow-up / free chat after results ----
    if (step === "follow_up" || step === "results") {
      addUser(text);

      // Detect intent to search a new route — keep card data, restart route collection
      if (wantsNewSearch(text)) {
        const cardSummary = buildCardSummary(travel);
        setTravel((t) => ({ ...t, origin: "", destination: "", departDate: "", returnDate: "" }));
        allResultsRef.current = [];
        shownCountRef.current = 0;
        addBot(
          `Sure! Let's find a new route.\n\n` +
          (cardSummary ? `I've kept your card details:\n${cardSummary}\n\nCabin: ${cabinLabel(travel.cabin)}\n\n` : "") +
          `Where would you like to fly from? Enter the city or airport code.`,
        );
        setStep("collect_origin");
        return;
      }

      // Detect intent to see more results from the last search
      if (wantsMoreResults(text)) {
        const remaining = allResultsRef.current.slice(shownCountRef.current);
        if (remaining.length === 0) {
          addBot(
            `You've already seen all ${allResultsRef.current.length} available results for this route! ` +
            `Say "new search" to find flights for a different route.`,
          );
          setStep("follow_up");
          return;
        }
        const nextBatch = remaining.slice(0, 10);
        const offset = shownCountRef.current;
        shownCountRef.current += nextBatch.length;
        addBot(
          `Here are ${nextBatch.length} more option${nextBatch.length > 1 ? "s" : ""}:`,
          "results",
          { items: nextBatch, rankOffset: offset },
        );
        const stillRemaining = allResultsRef.current.length - shownCountRef.current;
        setTimeout(() => {
          if (stillRemaining > 0) {
            addBot(
              `Showing ${shownCountRef.current} of ${allResultsRef.current.length} results. ` +
              `Say "show more" to see the remaining ${stillRemaining}.`,
            );
          } else {
            addBot(
              `That's all ${allResultsRef.current.length} results for this route! ` +
              `Ask me anything else, or say "new search" to search a different route.`,
            );
          }
        }, 300);
        setStep("follow_up");
        return;
      }

      // Tier 3: client-side points gap (no API call needed)
      if (isPointsGapQuery(text)) {
        addBot(computePointsGapAnswer(allResultsRef.current));
        setStep("follow_up");
        return;
      }

      // Tier 4: Multi-agent orchestrator handles everything else
      setBusy(true);
      try {
        const balances: Record<string, number> = {};
        for (const card of travel.selectedCards) {
          const pts = travel.miles[card];
          if (pts !== undefined) balances[CARD_PROGRAM_MAP[card]] = pts;
        }

        const res = await orchestrateQuery({
          message: text,
          origin: travel.origin || undefined,
          destination: travel.destination || undefined,
          cabin_class: travel.cabin || undefined,
          balances: Object.keys(balances).length > 0 ? balances : undefined,
          limit: 20,
        });

        const intermediate = res.intermediate_results as Record<string, unknown>;
        const rawResults = intermediate["optimization_results"];
        const rawExplanation = intermediate["explanation"];

        if (Array.isArray(rawResults) && rawResults.length > 0) {
          // Orchestrator called optimize_cards or analyze_what_if → show results cards
          const items = rawResults as OptimizeResultItem[];
          const explanation = rawExplanation as ExplainOptimization | null;
          const initialBatch = items.slice(0, 10);
          allResultsRef.current = items;
          shownCountRef.current = initialBatch.length;

          // Show the AI synthesis first, then the cards
          if (res.final_answer) addBot(res.final_answer);
          addBot("", "results", { items: initialBatch, explanation });

          const hasMore = items.length > initialBatch.length;
          if (hasMore) {
            setTimeout(() => {
              addBot(`Say "show more" for the remaining ${items.length - initialBatch.length} results.`);
            }, 400);
          }
        } else {
          // Knowledge / explanation / gap answer — show as text
          addBot(res.final_answer || "Here's what I found. Let me know if you have more questions.");
        }

        // Show which agents were used
        if (res.tools_used && res.tools_used.length > 0) {
          const agentNames: Record<string, string> = {
            optimize_cards: "Optimizer",
            search_routes: "Route Search",
            query_knowledge: "Knowledge Base",
            analyze_what_if: "What-If Analysis",
            compute_points_gap: "Points Gap",
          };
          const used = [...new Set(res.tools_used)]
            .map((t) => agentNames[t] ?? t)
            .join(" · ");
          setTimeout(() => {
            addBot(`Agents used: ${used}`, "agent-trace");
          }, 600);
        }

        setStep("follow_up");
      } catch {
        addBot("Sorry, I ran into an issue. Please try again.");
      } finally {
        setBusy(false);
      }
      return;
    }

    // ---- Guided flow ----
    switch (step) {

      // Step 0: greeting — parse intent from the message, skip steps we already know
      case "greeting": {
        addUser(text);
        const intent = parseGreetingIntent(text);

        // Build updated travel with whatever we could extract
        const updatedTravel: TravelData = {
          ...travel,
          ...(intent.origin      ? { origin:      intent.origin.code  } : {}),
          ...(intent.destination ? { destination: intent.destination.code } : {}),
          ...(intent.cabin       ? { cabin:        intent.cabin        } : {}),
        };
        setTravel(updatedTravel);

        const hasOrigin = !!intent.origin;
        const hasDest   = !!intent.destination;
        const hasCabin  = !!intent.cabin;

        // Cards already collected (retry scenario) + full route detected → search immediately
        if (updatedTravel.selectedCards.length > 0 && hasOrigin && hasDest) {
          if (hasCabin) {
            const cardSummary = buildCardSummary(updatedTravel);
            addBot(
              `Got it! ✈ ${intent.origin!.label} → ${intent.destination!.label} · ${cabinLabel(intent.cabin!)}\n${cardSummary}\n\nSearching now…`,
            );
            setStep("searching");
            runSearch(updatedTravel);
          } else {
            addBot(
              `Got it! Flying from ${intent.origin!.label} to ${intent.destination!.label}.\n\nI have your card details saved. Which cabin class would you like?`,
              "cabin-select",
            );
            setStep("retry_cabin");
          }
          break;
        }

        // First-time flow — jump to the earliest missing step
        if (hasOrigin && hasDest && hasCabin) {
          addBot(
            `Got it! Flying from ${intent.origin!.label} to ${intent.destination!.label} in ${cabinLabel(intent.cabin!)}.\n\nWhat's your departure date? (e.g. "May 25, 2026")`,
          );
          setStep("collect_depart_date");
        } else if (hasOrigin && hasDest) {
          addBot(
            `Got it! Flying from ${intent.origin!.label} to ${intent.destination!.label}.\n\nWhich cabin class would you prefer?`,
            "cabin-select",
          );
          setStep("collect_cabin");
        } else if (hasOrigin) {
          addBot(
            `Got it — departing from ${intent.origin!.label}.\n\nWhere are you flying to? Enter the destination city or airport code.`,
          );
          setStep("collect_destination");
        } else if (hasDest) {
          addBot(
            `Flying to ${intent.destination!.label} — great choice!\n\nWhere will you be departing from?`,
          );
          setStep("collect_origin");
        } else {
          // Nothing detected — ask for both airports together
          addBot(
            "Great! Let's find you the best award flights.\n\nWhere are you flying from and to? You can say something like:\n• \"New York to London\"\n• \"JFK to LHR\"\n• \"Chicago to Tokyo in business class\"",
          );
          setStep("collect_route");
        }
        break;
      }

      // Combined origin + destination
      case "collect_route": {
        addUser(text);
        const intent = parseGreetingIntent(text);
        if (intent.origin && intent.destination) {
          const updated: TravelData = {
            ...travel,
            origin: intent.origin.code,
            destination: intent.destination.code,
            ...(intent.cabin ? { cabin: intent.cabin } : {}),
          };
          setTravel(updated);
          if (updated.selectedCards.length > 0) {
            const cardSummary = buildCardSummary(updated);
            addBot(
              `${intent.origin.label} → ${intent.destination.label}!\n\nI have your card details saved:\n${cardSummary}\n\nWhich cabin class?`,
              "cabin-select",
            );
            setStep("retry_cabin");
          } else if (intent.cabin) {
            addBot(
              `${intent.origin.label} → ${intent.destination.label} in ${cabinLabel(intent.cabin)}!\n\nWhat is your departure date?`,
            );
            setStep("collect_depart_date");
          } else {
            addBot(
              `${intent.origin.label} → ${intent.destination.label} — great route!\n\nWhat is your departure date?`,
            );
            setStep("collect_depart_date");
          }
        } else if (intent.origin) {
          setTravel((t) => ({ ...t, origin: intent.origin!.code }));
          addBot(
            `Got it — departing from ${intent.origin.label}. Where are you headed to?`,
          );
          setStep("collect_destination");
        } else if (intent.destination) {
          setTravel((t) => ({ ...t, destination: intent.destination!.code }));
          addBot(
            `Flying to ${intent.destination.label}! Where are you departing from?`,
          );
          setStep("collect_origin");
        } else {
          addBot(
            `I didn't recognize those airports. Try something like "New York to London" or "JFK to LHR".`,
          );
        }
        break;
      }

      // Fallback: only destination known — ask for origin
      case "collect_origin": {
        addUser(text);
        const resolved = resolveAirport(text);
        if (!resolved) {
          addBot(
            `I didn't recognize "${text}" as an airport or city.\n\nTry the city name (e.g. "New York", "London", "Tokyo") or the 3-letter code (e.g. JFK, LHR, NRT).`,
          );
          return;
        }
        setTravel((t) => ({ ...t, origin: resolved.code }));
        addBot(
          `Got it — departing from ${resolved.label}.\n\nNow, where are you flying to? Enter the destination city or airport code.`,
        );
        setStep("collect_destination");
        break;
      }

      // Step: destination
      case "collect_destination": {
        addUser(text);
        const resolved = resolveAirport(text);
        if (!resolved) {
          addBot(
            `I didn't recognize "${text}" as an airport or city.\n\nTry typing the city name (e.g. "Paris", "Sydney", "Singapore") or the 3-letter code.`,
          );
          return;
        }
        if (resolved.code === travel.origin) {
          addBot("Your origin and destination can't be the same airport. Where are you flying to?");
          return;
        }
        setTravel((t) => ({ ...t, destination: resolved.code }));

        // If cards are already known, skip dates/cabin/card collection
        if (travel.selectedCards.length > 0) {
          const cardSummary = buildCardSummary(travel);
          addBot(
            `${travel.origin} → ${resolved.label}!\n\nI have your card details saved:\n${cardSummary}\n\nWould you like to keep ${cabinLabel(travel.cabin)} class, or fly a different cabin?`,
            "cabin-select",
          );
          setStep("retry_cabin");
        } else {
          addBot(
            `${travel.origin} → ${resolved.label} — excellent route!\n\nWhat is your departure date? (e.g. "May 25, 2026" or "25 May 2026")`,
          );
          setStep("collect_depart_date");
        }
        break;
      }

      // Step 3: departure date
      case "collect_depart_date": {
        addUser(text);
        setTravel((t) => ({ ...t, departDate: text.trim() }));
        addBot(
          `Noted — departing on ${text.trim()}.\n\nWill this be a round trip? If yes, what's your return date? (Or type "one way" if you're not returning.)`,
        );
        setStep("collect_return_date");
        break;
      }

      // Step 4: return date
      case "collect_return_date": {
        addUser(text);
        const isOneWay = !looksLikeADate(text.trim());
        const returnDate = isOneWay ? "" : text.trim();
        setTravel((t) => ({ ...t, returnDate }));
        addBot(
          `${isOneWay ? "One-way trip — noted!" : `Return on ${returnDate} — perfect!`}\n\nWhich cabin class would you prefer? Please click one of the options below:`,
          "cabin-select",
        );
        setStep("collect_cabin");
        break;
      }

      // Steps 5–7: miles collection
      case "collect_miles_amex":
      case "collect_miles_chase":
      case "collect_miles_citi": {
        addUser(text);
        const cardKey = step.replace("collect_miles_", "") as CardKey;
        const pts = parsePositiveInt(text);
        if (pts === null) {
          addBot(
            `Please enter a valid number for your ${CARD_LABELS[cardKey]} points (e.g. 60000 or 60,000).`,
          );
          return;
        }
        const newMiles = { ...travel.miles, [cardKey]: pts };
        const newTravel = { ...travel, miles: newMiles };
        setTravel(newTravel);

        const next = nextMilesStep(newTravel.selectedCards, newMiles);
        if (next === "searching") {
          setStep("searching");
          addBot(
            `Got it — ${formatPoints(pts)} ${CARD_POINTS_LABEL[cardKey]}.\n\n✈ Searching for the best award options for your trip...\n\n${newTravel.origin} → ${newTravel.destination} · ${cabinLabel(newTravel.cabin)} · ${newTravel.departDate}${newTravel.returnDate ? ` → ${newTravel.returnDate}` : " (one way)"}`,
          );
          await runSearch(newTravel);
        } else {
          setStep(next);
          const nextCard = next.replace("collect_miles_", "") as CardKey;
          addBot(
            `Got it — ${formatPoints(pts)} ${CARD_POINTS_LABEL[cardKey]}.\n\nHow many ${CARD_POINTS_LABEL[nextCard]} do you have with ${CARD_LABELS[nextCard]}? (e.g. 45,000)`,
          );
        }
        break;
      }

      default:
        break;
    }

    inputRef.current?.focus();
  }, [input, busy, step, travel]);

  // ---------------------------------------------------------------------------
  // Cabin selection
  // ---------------------------------------------------------------------------

  function handleCabinSelect(cabin: CabinValue) {
    const label = cabinLabel(cabin);
    addUser(label);
    const newTravel = { ...travel, cabin };
    setTravel(newTravel);

    if (step === "retry_cabin") {
      // Cards already known — go straight to search
      const cardSummary = buildCardSummary(newTravel);
      addBot(
        `${label} — let's search!\n\n✈ ${newTravel.origin} → ${newTravel.destination} · ${label}\n${cardSummary}`,
      );
      setStep("searching");
      runSearch(newTravel);
    } else {
      // Normal first-time flow — collect cards next
      addBot(
        `${label} — great choice!\n\nNow let's look at your reward cards. Which credit card reward programs do you currently hold? Select all that apply:`,
        "card-select",
      );
      setStep("collect_cards");
    }
  }

  // ---------------------------------------------------------------------------
  // Card picker confirmation
  // ---------------------------------------------------------------------------

  function handleCardsConfirm() {
    const selected = cardPickerCards;

    if (selected.length === 0) {
      addUser("I don't have any of these cards (N/A)");
      setTravel((t) => ({ ...t, selectedCards: [] }));
      addBot(
        "No problem! Without reward card points, I can't run a transfer optimization.\n\nIf you ever sign up for an Amex, Chase, or Citi card, come back and I can help you maximize your points!\n\nWould you like to search another trip? Type anything to start over.",
      );
      setStep("greeting");
      setTravel(INITIAL_TRAVEL);
      setCardPickerCards([]);
      return;
    }

    const cardNames = selected.map((c) => CARD_LABELS[c]).join(", ");
    addUser(`I have: ${cardNames}`);
    setTravel((t) => ({ ...t, selectedCards: selected }));
    setCardPickerCards([]);

    const firstCard = selected[0];
    setStep(`collect_miles_${firstCard}` as ConvStep);
    addBot(
      `You have ${cardNames}.\n\nLet's start with your ${CARD_LABELS[firstCard]} balance. How many ${CARD_POINTS_LABEL[firstCard]} do you currently have?\n\n(Just type the number, e.g. 60,000)`,
    );
  }

  // ---------------------------------------------------------------------------
  // Run search
  // ---------------------------------------------------------------------------

  async function runSearch(t: TravelData) {
    setBusy(true);
    try {
      const balances: Record<string, number> = {};
      for (const card of t.selectedCards) {
        const pts = t.miles[card];
        if (pts !== undefined) balances[CARD_PROGRAM_MAP[card]] = pts;
      }

      const balanceSummary = t.selectedCards
        .map((c) => `${CARD_LABELS[c]}: ${formatPoints(t.miles[c] ?? 0)} pts`)
        .join(", ");

      const res = await agentQuery({
        message: `Find best award flights from ${t.origin} to ${t.destination} in ${t.cabin} class. Balances: ${balanceSummary}`,
        origin: t.origin,
        destination: t.destination,
        cabin_class: t.cabin,
        balances,
        limit: 30,
      });

      const intermediate = res.intermediate_results as Record<string, unknown>;
      const rawResults = intermediate["optimization_results"];
      const rawExplanation = intermediate["explanation"];

      const items: OptimizeResultItem[] = Array.isArray(rawResults)
        ? (rawResults as OptimizeResultItem[])
        : [];
      const explanation = rawExplanation as ExplainOptimization | null;

      if (items.length === 0) {
        // Preserve card/miles/cabin — only reset the route so user can try again
        const cardSummary = buildCardSummary(t);
        setTravel((prev) => ({ ...prev, origin: "", destination: "", departDate: "", returnDate: "" }));
        allResultsRef.current = [];
        shownCountRef.current = 0;
        addBot(
          `No award flights found for ${t.origin} → ${t.destination} in ${cabinLabel(t.cabin)}.\n\n` +
          `This usually means the route isn't in our database yet, or no transfer-partner airlines service it.\n\n` +
          `💡 Try major hubs: JFK, LAX, LHR, DXB, SIN, NRT, CDG, ORD.\n\n` +
          (cardSummary ? `✅ Your card details are saved:\n${cardSummary}\n\n` : "") +
          `Where would you like to fly from instead?`,
        );
        setStep("collect_origin");
      } else {
        // Store all results for pagination; show first 10 upfront
        allResultsRef.current = items;
        const initialCount = Math.min(10, items.length);
        shownCountRef.current = initialCount;
        const initialBatch = items.slice(0, initialCount);

        const affordable = items.filter((i) => i.affordable);
        const topLabel =
          affordable.length > 0
            ? `I found ${affordable.length} affordable option${affordable.length > 1 ? "s" : ""} out of ${items.length} total for your trip! Here are the top ${initialCount}:`
            : `I found ${items.length} option${items.length > 1 ? "s" : ""}, though none are fully affordable with your current balances. Here are the top ${initialCount}:`;

        addBot(topLabel, "results", { items: initialBatch, explanation });
        setStep("results");

        setTimeout(() => {
          const cardSummary = buildCardSummary(t);
          const hasMore = items.length > initialCount;
          addBot(
            `That's your award flight summary!\n\nFeel free to ask me anything:\n• "Why was this the best option?"\n• "What if I use only Chase?"\n• "Show me economy options instead"\n• "How many more points do I need?"` +
            (hasMore ? `\n• **"Show me more flights"** to see the remaining ${items.length - initialCount} results` : "") +
            `\n\nOr say **"new search"** to find flights for a different route — I'll keep your card details${cardSummary ? ` (${cardSummary})` : ""}.`,
          );
          setStep("follow_up");
        }, 600);
      }
    } catch (err) {
      addBot(
        `Something went wrong while searching: ${err instanceof Error ? err.message : "Unknown error"}.\n\nPlease try again — type anything to start a new search.`,
        "error",
      );
      setStep("greeting");
      setTravel(INITIAL_TRAVEL);
    } finally {
      setBusy(false);
    }
  }

  // ---------------------------------------------------------------------------
  // Clear chat
  // ---------------------------------------------------------------------------

  function handleClearChat() {
    // Wipe persisted state
    localStorage.removeItem("thinkmiles_messages");
    localStorage.removeItem("thinkmiles_step");
    localStorage.removeItem("thinkmiles_travel");
    localStorage.removeItem("thinkmiles_results");
    localStorage.removeItem("thinkmiles_shown_count");
    // Reset in-memory state
    allResultsRef.current = [];
    shownCountRef.current = 0;
    setTravel(INITIAL_TRAVEL);
    setCardPickerCards([]);
    setInput("");
    // Re-show greeting
    const name = localStorage.getItem("thinkmiles_user") || "traveler";
    setMessages([
      botMsg(
        `Hello, ${name}! 👋 Welcome to ThinkMiles!\n\nI'm here to help you find the best award flights using your credit card reward points — so you can fly in style for a fraction of the cash price.\n\nWhenever you're ready, type anything and I'll walk you through it step by step.`,
      ),
    ]);
    setStep("greeting");
  }

  // ---------------------------------------------------------------------------
  // Logout
  // ---------------------------------------------------------------------------

  function handleLogout() {
    document.cookie = "thinkmiles_token=; path=/; max-age=0";
    localStorage.removeItem("thinkmiles_user");
    // Also clear chat history on logout
    localStorage.removeItem("thinkmiles_messages");
    localStorage.removeItem("thinkmiles_step");
    localStorage.removeItem("thinkmiles_travel");
    localStorage.removeItem("thinkmiles_results");
    localStorage.removeItem("thinkmiles_shown_count");
    router.push("/login");
  }

  // ---------------------------------------------------------------------------
  // Input state
  // ---------------------------------------------------------------------------

  const inputDisabled =
    busy ||
    step === "collect_cabin" ||
    step === "retry_cabin" ||
    step === "collect_cards" ||
    step === "searching";

  const inputPlaceholder = (() => {
    if (busy || step === "searching") return "Searching for award flights…";
    if (step === "collect_cabin" || step === "retry_cabin") return "Click a cabin class button above…";
    if (step === "collect_cards") return "Select your cards above, then click Continue…";
    if (step === "greeting") return "Type anything to get started…";
    if (step === "collect_route") return "e.g. New York to London, or JFK to LHR";
    if (step === "collect_origin") return "City or airport code (e.g. New York or JFK)";
    if (step === "collect_destination") return "City or airport code (e.g. London or LHR)";
    if (step === "collect_depart_date") return "Or type a date (e.g. May 25, 2026)";
    if (step === "collect_return_date") return "Or type a return date — anything else = one way";
    if (step === "collect_miles_amex") return "Your Amex points (e.g. 60,000)";
    if (step === "collect_miles_chase") return "Your Chase points (e.g. 40,000)";
    if (step === "collect_miles_citi") return "Your Citi points (e.g. 20,000)";
    return "Type your message…";
  })();

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------

  return (
    <div className="flex h-screen flex-col bg-slate-50">
      {/* Header */}
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-600 text-lg shadow">
            ✈
          </div>
          <div>
            <div className="text-sm font-bold text-slate-800">ThinkMiles</div>
            <div className="text-[11px] text-slate-400">Award travel optimizer</div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="hidden text-xs text-slate-400 sm:block">
            Hello,{" "}
            <span className="font-medium text-slate-600">{username}</span>
          </span>
          <button
            onClick={() => router.push("/home")}
            title="Go to home"
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-500 hover:bg-slate-50 transition-colors flex items-center gap-1.5"
          >
            <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" />
            </svg>
            <span className="hidden sm:inline">Home</span>
          </button>
          <button
            onClick={handleClearChat}
            title="Clear chat history"
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-500 hover:bg-slate-50 transition-colors flex items-center gap-1.5"
          >
            <svg className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6M9 7h6m-7 0a1 1 0 01-1-1V5a1 1 0 011-1h8a1 1 0 011 1v1a1 1 0 01-1 1H9z" />
            </svg>
            <span className="hidden sm:inline">Clear chat</span>
          </button>
          <button
            onClick={handleLogout}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-500 hover:bg-slate-50 transition-colors"
          >
            Sign out
          </button>
        </div>
      </header>

      {/* Chat area */}
      <div ref={listRef} className="flex-1 overflow-y-auto px-4 py-6">
        <div className="mx-auto max-w-2xl space-y-4">
          {messages.map((msg) =>
            msg.role === "bot" ? (
              <BotBubble key={msg.id} msg={msg} />
            ) : (
              <UserBubble key={msg.id} msg={msg} />
            ),
          )}

          {/* Cabin buttons — first-time flow and retry-cabin flow */}
          {(step === "collect_cabin" || step === "retry_cabin") && (
            <div className="pl-11">
              <CabinButtons
                onSelect={handleCabinSelect}
                currentCabin={step === "retry_cabin" ? travel.cabin : undefined}
              />
            </div>
          )}

          {/* Departure date picker */}
          {step === "collect_depart_date" && (
            <div className="pl-11">
              <DatePicker onSelect={handleDepartDateSelect} />
            </div>
          )}

          {/* Return date picker */}
          {step === "collect_return_date" && (
            <div className="pl-11">
              <ReturnDatePicker onSelect={handleReturnDateSelect} />
            </div>
          )}

          {/* Card picker */}
          {step === "collect_cards" && (
            <div className="pl-11">
              <CardSelector
                selected={cardPickerCards}
                onChange={setCardPickerCards}
                onConfirm={handleCardsConfirm}
              />
            </div>
          )}

          {/* Typing indicator */}
          {busy && (
            <div className="flex items-start gap-3">
              <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-blue-600 text-sm shadow">
                ✈
              </div>
              <div className="rounded-2xl rounded-tl-sm bg-white px-4 py-3 shadow-sm ring-1 ring-slate-100">
                <div className="flex gap-1 items-center">
                  <span
                    className="h-2 w-2 rounded-full bg-blue-400 animate-bounce"
                    style={{ animationDelay: "0ms" }}
                  />
                  <span
                    className="h-2 w-2 rounded-full bg-blue-400 animate-bounce"
                    style={{ animationDelay: "150ms" }}
                  />
                  <span
                    className="h-2 w-2 rounded-full bg-blue-400 animate-bounce"
                    style={{ animationDelay: "300ms" }}
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Input bar */}
      <div className="border-t border-slate-200 bg-white px-4 py-3">
        <div className="mx-auto max-w-2xl">
          <div className="flex items-end gap-2">
            <textarea
              ref={inputRef}
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={inputDisabled}
              placeholder={inputPlaceholder}
              className="max-h-32 min-h-[44px] flex-1 resize-none rounded-2xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm text-slate-800 placeholder-slate-400 outline-none focus:border-blue-400 focus:bg-white focus:ring-1 focus:ring-blue-400 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
            />
            <button
              onClick={handleSend}
              disabled={inputDisabled || !input.trim()}
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-blue-600 text-white shadow disabled:opacity-40 hover:bg-blue-500 active:bg-blue-700 transition-colors"
            >
              <svg className="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" />
              </svg>
            </button>
          </div>
          <div className="mt-1.5 text-[10px] text-slate-400 text-center">
            Press Enter to send · Award data is simulated for demonstration purposes
          </div>
        </div>
      </div>
    </div>
  );
}
