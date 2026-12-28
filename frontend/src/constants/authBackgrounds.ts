/**
 * Pictures behind the login and register pages, in public/assets/background/. All of them are
 * AI-generated, which AuthFooter says on the page; tests/authBackgrounds.test.mjs checks that
 * this list and the folder match.
 */
const FILES = [
  'background1.jpg',
  'background2.jpg',
  'background3.jpg',
  'background4.jpg',
  'background6.jpg',
  'background7.jpg',
  'background8.jpg',
  'background9.jpg',
  'background10.jpg',
]

export const AUTH_BACKGROUNDS = FILES.map((file) => `${import.meta.env.BASE_URL}assets/background/${file}`)
