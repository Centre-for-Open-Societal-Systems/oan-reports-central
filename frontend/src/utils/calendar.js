/**
 * Ethiopian and Gregorian calendar dates, converted through the Julian day number.
 * Ethiopian months: 12 of 30 days, then Pagume (5 days, 6 in the year before a Gregorian leap year).
 */

const ETHIOPIAN_EPOCH = 1723856

const gregorianMonths = (lang) =>
  [...Array(12)].map((_, i) => new Intl.DateTimeFormat(lang, { month: 'short', timeZone: 'UTC' }).format(Date.UTC(2026, i, 1)))

const MONTHS = {
  gregorian: { en: gregorianMonths('en'), am: gregorianMonths('am') },
  ethiopian: {
    en: ['Meskerem', 'Tikimt', 'Hidar', 'Tahsas', 'Tir', 'Yekatit', 'Megabit', 'Miyazya', 'Ginbot', 'Sene', 'Hamle', 'Nehase', 'Pagume'],
    am: ['መስከረም', 'ጥቅምት', 'ኅዳር', 'ታኅሣሥ', 'ጥር', 'የካቲት', 'መጋቢት', 'ሚያዝያ', 'ግንቦት', 'ሰኔ', 'ሐምሌ', 'ነሐሴ', 'ጳጉሜን'],
  },
}

function gregorianToJdn(y, m, d) {
  const a = Math.floor((14 - m) / 12)
  const yy = y + 4800 - a
  const mm = m + 12 * a - 3
  return d + Math.floor((153 * mm + 2) / 5) + 365 * yy + Math.floor(yy / 4) - Math.floor(yy / 100) + Math.floor(yy / 400) - 32045
}

function jdnToGregorian(jdn) {
  const a = jdn + 32044
  const b = Math.floor((4 * a + 3) / 146097)
  const c = a - Math.floor((146097 * b) / 4)
  const d = Math.floor((4 * c + 3) / 1461)
  const e = c - Math.floor((1461 * d) / 4)
  const m = Math.floor((5 * e + 2) / 153)
  return [100 * b + d - 4800 + Math.floor(m / 10), m + 3 - 12 * Math.floor(m / 10), e - Math.floor((153 * m + 2) / 5) + 1]
}

function ethiopianToJdn(y, m, d) {
  return ETHIOPIAN_EPOCH + 365 + 365 * (y - 1) + Math.floor(y / 4) + 30 * m + d - 31
}

function jdnToEthiopian(jdn) {
  const r = (((jdn - ETHIOPIAN_EPOCH) % 1461) + 1461) % 1461
  const n = (r % 365) + 365 * Math.floor(r / 1460)
  const y = 4 * Math.floor((jdn - ETHIOPIAN_EPOCH) / 1461) + Math.floor(r / 365) - Math.floor(r / 1460)
  return [y, Math.floor(n / 30) + 1, (n % 30) + 1]
}

/** [y, m, d] in one calendar -> [y, m, d] in the other (or the same). */
export function convert([y, m, d], from, to) {
  if (from === to) return [y, m, d]
  return from === 'gregorian' ? jdnToEthiopian(gregorianToJdn(y, m, d)) : jdnToGregorian(ethiopianToJdn(y, m, d))
}

const DAY = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/
const MONTH = /^(\d{4})-(\d{2})$/

/**
 * A date written by an upstream ('2026-12-18', '2026-12-18T09:30:00Z', '2026-12') in `source`,
 * shown in `calendar`. Anything else is returned as it is.
 * Times carry their date in the user's time zone; a month bucket is only relabelled, never moved
 * to another calendar (its days would not line up).
 */
export function formatDate(value, { source = 'gregorian', calendar = 'ethiopian', lang = 'en', time = false } = {}) {
  const s = String(value ?? '')
  const names = (cal) => MONTHS[cal][lang] || MONTHS[cal].en
  const month = s.match(MONTH)
  if (month) return `${names(source)[Number(month[2]) - 1]} ${month[1]}`
  const day = s.match(DAY)
  if (!day) return s
  let ymd = [Number(day[1]), Number(day[2]), Number(day[3])]
  let clock = day[4] ? `${day[4]}:${day[5]}` : ''
  if (day[4] && source === 'gregorian' && /[zZ]|[+-]\d{2}:?\d{2}$/.test(s)) {
    const local = new Date(s)
    ymd = [local.getFullYear(), local.getMonth() + 1, local.getDate()]
    clock = `${String(local.getHours()).padStart(2, '0')}:${String(local.getMinutes()).padStart(2, '0')}`
  }
  const [y, m, d] = convert(ymd, source, calendar)
  const text = `${d} ${names(calendar)[m - 1]} ${y}`
  return time && clock ? `${text}, ${clock}` : text
}

export const isDateText = (v) => typeof v === 'string' && (DAY.test(v) || MONTH.test(v))
