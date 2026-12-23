# SINYAL homepage

The public homepage lives in the Next.js frontend at `frontend/app/page.tsx`, with styles in `frontend/app/styles.css`. The sector content describes SINYAL's three monitoring inputs. Django does not render a public homepage. In the one-service deployment, Django listens only on loopback; its `/` route remains the legacy authenticated signal map, and `/beranda/` no longer exists.

## Hero artwork

The built-in image generation tool produced the landscape. Sharp converted it to WebP at quality 88 for `surveilans/static/surveilans/img/beranda.webp`.

### Generation prompt

Ultra wide cinematic panoramic 2.7:1 landscape photograph for the full bleed hero background of an Indonesian early warning homepage. Breathtaking aerial view over misty lush volcanic mountain ridges of East Java at blue hour sunrise, a distinct dramatic ribbed volcanic cone and white plume of steam on the RIGHT at x=73%, peaks rising over layers of low clouds, winding cultivated green valley with a small Indonesian village and tiny warm lights in the foreground on the right. Subtle pale peach golden light from the far right horizon, layered soft blue clouds and distant blue mountains against a cool dusky blue sky, dark rich teal green foreground. Moody high contrast yet crisp and luminous documentary travel photography, highly detailed, natural. Keep the LEFT 45 percent calm and much darker deep navy shadowy blue hills for future text overlay. Edge-to-edge photo only. No graphics, no text, no labels, no interface, no borders.
