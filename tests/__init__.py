"""Testler gerçek bilgisayarı kapatmamalı: tüm test sürecinde OS kapatması kilitli."""
import os

os.environ["PERA_BLOCK_OS_SHUTDOWN"] = "1"
