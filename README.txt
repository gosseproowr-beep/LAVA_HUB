LAVA HUB - تحديث تجميع الصور والفيديوهات كألبومات

1) أوقف البوت أولاً في Termux بالضغط على Ctrl+C.
2) خذ نسخة احتياطية من handlers.py و bot.py:
   cp handlers.py handlers.py.backup
   cp bot.py bot.py.backup
3) فك ضغط هذا الملف داخل مجلد LAVA_HUB ووافق على استبدال handlers.py و bot.py فقط.
4) لا تستبدل database.py ولا تحذف lava_hub.sqlite3 أو .env أو developer.mp4 أو welcome.png.
5) افحص الملفات:
   python -m py_compile bot.py database.py handlers.py
6) شغّل:
   python -u bot.py

الصور والفيديوهات تُرسل كألبومات حتى 10 عناصر في الألبوم الواحد.
العناصر الأخرى تُرسل منفردة. تُحذف رسائل الوسائط بعد 10 ثوانٍ.
