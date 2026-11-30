# MANEX Sans

### Precision, with presence.

**MANEX Sans** is an original typeface developed by **MANEX Labs**, designed for modern digital experiences, premium interfaces, and technology products.

Built around clarity, precision, and understated character, MANEX Sans combines refined proportions with distinctive letterforms to create a cohesive typographic identity.

## About

MANEX Sans is designed to serve as the signature typeface across the MANEX ecosystem, including browsers, applications, interfaces, and digital products.

Its design philosophy:

- Precision meets softness.
- Confidence meets elegance.
- Minimalism without generic styling.
- Distinctive character without unnecessary complexity.
- Readability across modern digital interfaces.

## Font Family

MANEX Sans currently includes four weights:

| Weight | CSS Weight |
|---|---:|
| Regular | 400 |
| Medium | 500 |
| Semibold | 600 |
| Bold | 700 |

## Installation

Download the font files from this repository.

### Web usage

The recommended web format is WOFF2.

Place the font files inside your project's `public/fonts/` directory.

Add the following CSS:

```css
@font-face {
  font-family: "MANEX Sans";
  src: url("/fonts/MANEX-Sans-Regular.woff2") format("woff2");
  font-weight: 400;
  font-style: normal;
  font-display: swap;
}

@font-face {
  font-family: "MANEX Sans";
  src: url("/fonts/MANEX-Sans-Medium.woff2") format("woff2");
  font-weight: 500;
  font-style: normal;
  font-display: swap;
}

@font-face {
  font-family: "MANEX Sans";
  src: url("/fonts/MANEX-Sans-Semibold.woff2") format("woff2");
  font-weight: 600;
  font-style: normal;
  font-display: swap;
}

@font-face {
  font-family: "MANEX Sans";
  src: url("/fonts/MANEX-Sans-Bold.woff2") format("woff2");
  font-weight: 700;
  font-style: normal;
  font-display: swap;
}
```

Use the font in your CSS:

```css
body {
  font-family: "MANEX Sans", sans-serif;
}
```

## Repository Structure

```text
manex-sans/
├── TTF/
├── WOFF2/
├── scripts/
├── reports/
├── README.md
├── LICENSE
└── COPYRIGHT.txt
```

## Development

MANEX Sans is developed and maintained by MANEX Labs.

The font family is designed to evolve alongside the MANEX ecosystem, with continued improvements to glyph coverage, character consistency, and typographic quality.

## Credits

**Typeface:** MANEX Sans  
**Foundry:** MANEX Labs  
**Version:** 1.0  
**Tagline:** Precision, with presence.

---

© 2026 MANEX Labs. All rights reserved.

See [COPYRIGHT.txt](COPYRIGHT.txt) for copyright and usage information.
