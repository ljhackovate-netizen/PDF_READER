"""
Groq Service — generates HTML, CSS, JS in separate calls to avoid JSON breakage
"""
from __future__ import annotations
import re
from loguru import logger
from groq import AsyncGroq
from config import settings


class GroqService:
    def __init__(self):
        self.client = AsyncGroq(api_key=settings.GROQ_API_KEY)
        self.model = "llama-3.3-70b-versatile"

    async def generate_html_css_js(self, layout_json: dict, assets_map: dict) -> dict:
        logger.info("GroqService generate → {} (3-call split mode)", self.model)

        # Build clean asset list
        asset_lines = []
        for slot_id, info in assets_map.items():
            if info.get("path"):
                asset_lines.append(f'{slot_id}: {info["path"]} ({info.get("matched_asset_name","")})')
        assets_str = "\n".join(asset_lines[:30])  # limit to 30 assets

        # Extract key info from blueprint
        import json
        bp = layout_json
        colors = bp.get("color_palette", {})
        primary = colors.get("primary", "#0d4f5c")
        accent = colors.get("accent", "#e8692c")
        nav_items = bp.get("navigation", {}).get("items", ["HOME","COUPONS","REVIEWS","CONTACT US","MAKE A PAYMENT","HEATING","COOLING","ELECTRICAL","GENERATOR","SERVICE AREAS","ABOUT US"])
        hero = bp.get("hero", {})
        headline = hero.get("headline_text", "THE HOUSEHOLD NAME FOR QUALITY & TRUST")

        # ── CALL 1: HTML ─────────────────────────────────────
        html = await self._generate_html(nav_items, headline, assets_str, primary, accent)
        
        # ── CALL 2: CSS ──────────────────────────────────────
        css = await self._generate_css(primary, accent, assets_str)
        
        # ── CALL 3: JS ───────────────────────────────────────
        js = await self._generate_js()

        return {
            "html": html,
            "css": css, 
            "js": js,
            "confidence_score": 0.72,
            "_model_used": self.model
        }

    async def _call(self, system: str, user: str, max_tokens: int = 4000) -> str:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user}
            ],
            max_tokens=max_tokens,
            temperature=0.2,
        )
        return response.choices[0].message.content.strip()

    async def _generate_html(self, nav_items, headline, assets_str, primary, accent) -> str:
        system = "You are a frontend developer. Output ONLY raw HTML code. No markdown. No explanation. Start with <!DOCTYPE html> and end with </html>."
        
        prompt = f"""Generate a complete HVAC company website HTML file.
Use these exact image paths in src and background-image (they are real files):
{assets_str}

PRIMARY COLOR: {primary}
ACCENT COLOR: {accent}
HEADLINE: {headline}

Build this EXACT structure:
1. <header> - sticky top bar with phone number + "ONLINE SYSTEM QUOTE" orange button
2. <nav> - dark teal navbar with logo img src="/assets/acosta-logo.png" and these links: {nav_items}
3. <section id="hero"> - hero with background-image slider (3 slides), headline "{headline}", subtext, two buttons
4. <section id="badges"> - 3 trust badges using /assets/badge1.png /assets/badge2.png /assets/badge3.png with labels "Same-Day Services" "Satisfaction Guaranteed" "Family-Owned & Operated"  
5. <section id="services"> - 4 service cards with images /assets/topserv1.jpg.jpeg /assets/topserv2.jpg.jpeg /assets/topserv3.jpg.jpeg /assets/topserv4.jpg.jpeg
6. <section id="about"> - two column, text left, img right using /assets/sec1-acostabg.jpg.jpeg
7. <section id="stats"> - 4 animated counters: data-target="50" "10000" "24" "100"
8. <section id="usp"> - 4 USP cards with /assets/usppic1.jpg.jpeg /assets/usppic2.jpg.jpeg /assets/usppic5.jpg.jpeg /assets/usppic4.jpg.jpeg  
9. <section id="testimonials"> - testimonials slider with 3 reviews
10. <section id="cta"> - orange background CTA with phone 704-233-7656 and schedule button
11. <footer> - dark navy, 4 columns, copyright

Link to: <link rel="stylesheet" href="style.css"> and <script src="script.js" defer></script>
Output ONLY the complete HTML. Nothing else."""

        raw = await self._call(system, prompt, max_tokens=4000)
        # Strip any accidental markdown
        raw = re.sub(r'^```html\s*', '', raw)
        raw = re.sub(r'^```\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        return raw.strip()

    async def _generate_css(self, primary, accent, assets_str) -> str:
        system = "You are a CSS expert. Output ONLY raw CSS code. No markdown. No explanation. Start with @import or :root."
        
        prompt = f"""Generate complete CSS for a professional HVAC company website.

:root variables MUST include:
--primary: {primary};
--accent: {accent};  
--primary-dark: #083540;
--navy: #0a1628;
--white: #ffffff;
--text-dark: #1a1a1a;

MUST INCLUDE ALL OF THESE:
1. Google Fonts: @import url('https://fonts.googleapis.com/css2?family=Oswald:wght@400;600;700&family=Open+Sans:wght@400;600&display=swap');
2. Reset: *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
3. html {{ scroll-behavior: smooth; }}
4. Sticky header/nav: position fixed, top 0, z-index 1000, background var(--primary)
5. .nav-scrolled class that darkens the navbar on scroll
6. Hero section: min-height 85vh, position relative, overflow hidden
7. .slide class: position absolute, width 100%, height 100%, background-size cover, background-position center, transition opacity 0.8s ease, opacity 0
8. .slide.active: opacity 1
9. .slide::before overlay: background rgba(0,0,0,0.55)
10. Service cards: hover transform translateY(-8px), box-shadow 0 12px 30px rgba(0,0,0,0.2), transition all 0.3s ease
11. Trust badges: hexagon shape using clip-path: polygon(50% 0%, 100% 25%, 100% 75%, 50% 100%, 0% 75%, 0% 25%)
12. Stats section: dark teal background, orange numbers (font-size 3rem, font-weight 700)
13. USP cards: dark background, fade-in-up animation on .animate-in class
14. Testimonials: carousel with overflow hidden
15. CTA section: background var(--accent), full width
16. Footer: background var(--navy), color white
17. Hamburger menu: .hamburger, .nav-mobile classes
18. @media (max-width: 768px) responsive rules for all sections
19. @media (max-width: 1200px) tablet rules
20. Button styles: .btn-primary (orange), .btn-outline (transparent with white border)
21. All transitions: 0.3s ease
22. Image containers: overflow hidden so scale(1.05) works on hover

Output ONLY the complete CSS. Nothing else."""

        raw = await self._call(system, prompt, max_tokens=4000)
        raw = re.sub(r'^```css\s*', '', raw)
        raw = re.sub(r'^```\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        return raw.strip()

    async def _generate_js(self) -> str:
        system = "You are a JavaScript expert. Output ONLY raw JS code. No markdown. No explanation."
        
        prompt = """Generate complete vanilla JavaScript for a professional HVAC website.

IMPLEMENT ALL OF THESE:

1. STICKY NAV — adds class 'nav-scrolled' when scrollY > 50
window.addEventListener('scroll', () => {
  nav.classList.toggle('nav-scrolled', window.scrollY > 50);
});

2. HERO SLIDER — auto-plays every 5 seconds with fade transition
- Select all .slide elements
- Keep track of currentSlide index
- setInterval every 5000ms: remove .active from current, add .active to next
- Previous/Next buttons: prevBtn, nextBtn click handlers
- Dot indicators: clicking dots jumps to that slide

3. STATS COUNTER — counts up from 0 using IntersectionObserver
- Select all [data-target] elements
- When element enters viewport: animate count from 0 to data-target over 2000ms
- Use requestAnimationFrame for smooth animation
- Format: add "+" suffix for values > 100

4. SCROLL ANIMATIONS — fade in from bottom
- Select all .animate-on-scroll elements
- IntersectionObserver: when 20% visible, add class 'animate-in'
- CSS handles the actual animation

5. MOBILE HAMBURGER MENU
- Toggle .nav-open class on nav when hamburger clicked
- Close menu when any nav link is clicked
- Close menu when clicking outside nav

6. TESTIMONIALS SLIDER
- Auto-play every 4 seconds
- Show one testimonial at a time
- Dot navigation

7. SMOOTH SCROLL
- All anchor links scroll smoothly to target section
- Offset by 80px for fixed navbar height

8. ACTIVE NAV LINKS
- IntersectionObserver on each section
- When section is 50% visible, add 'active' class to corresponding nav link

Write complete production-ready code. No placeholders. No TODO comments.
Output ONLY the JavaScript. Nothing else."""

        raw = await self._call(system, prompt, max_tokens=3000)
        raw = re.sub(r'^```javascript\s*', '', raw)
        raw = re.sub(r'^```js\s*', '', raw)
        raw = re.sub(r'^```\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        return raw.strip()
