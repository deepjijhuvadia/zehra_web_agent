"""
Dinamik Web Agent — browser-use + Google Gemini  (Windows uyumlu sürüm)

ÖNEMLİ: Bu dosyayı 'browser-use-main' klasörünün DIŞINDA, temiz bir klasörde
çalıştır (örn: Masaüstü\web-agent). Aynı klasörde .env dosyası olmalı.

Kurulum (bir kere):
    pip install browser-use python-dotenv
    playwright install chromium

.env dosyası (bu dosyanın yanında):
    GOOGLE_API_KEY=senin_gemini_anahtarin

Çalıştırma:
    python dinamik_web_agent.py
"""

import asyncio
import os

from dotenv import load_dotenv

load_dotenv()  # .env icindeki GOOGLE_API_KEY'i yukler

# --- API anahtari kontrolu (en sik hata burada) ---
if not os.getenv("GOOGLE_API_KEY"):
    print("\n[HATA] GOOGLE_API_KEY bulunamadi!")
    print("Bu dosyanin yaninda '.env' adinda bir dosya olmali ve icinde su satir bulunmali:")
    print("    GOOGLE_API_KEY=senin_anahtarin")
    print("Anahtari buradan ucretsiz al: https://aistudio.google.com/apikey\n")
    raise SystemExit(1)

from browser_use import Agent, BrowserSession, ChatGoogle


async def gorevi_calistir(task: str) -> None:
    browser_session = BrowserSession(headless=False)  # Chrome gorunur acilir
    llm = ChatGoogle(model="gemini-2.5-flash")

    agent = Agent(
        task=task,
        llm=llm,
        browser_session=browser_session,
        use_vision=True,
    )

    try:
        history = await agent.run(max_steps=30)
        print("\n=== SONUC ===")
        print(history.final_result() or "(model bir sonuc metni uretmedi)")
    except Exception as e:
        # Gercek hatayi gizlemeden goster
        print("\n=== HATA OLUSTU ===")
        print(f"{type(e).__name__}: {e}")
    finally:
        # Tarayiciyi duzgunce kapat (kapanis gurultusunu onler)
        await browser_session.kill()


def main() -> None:
    if os.name == "nt":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    print("Ne yapmami istersin? (orn: trendyol'a gir, kulaklik ara, ilk 5 urunun fiyatini soyle)")
    task = input("> ").strip()
    if not task:
        task = "google.com'a gir ve 'browser use' aramasi yap"

    asyncio.run(gorevi_calistir(task))


if __name__ == "__main__":
    main()
