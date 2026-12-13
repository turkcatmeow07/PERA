# Pear animasyon kataloğu

Bu sürümde 119 animasyon ve 6105 kare vardır; bunların 46'sı (hareket molası egzersizleri, nefes, duygular, tutma, çay/simit/ayran, kış, küsme, solma, kenardan bakma, oyun sahneleri) 4.16.1'de eklendi ve henüz davranışa bağlı değildir (Tur 9–12). 4.17.0'dan itibaren şunlar bağlıdır: `held_body*` (gövdeden tutma), `ex_*`, `drink_water`, `tired_pant`, `calm_breath*` (hareket molası), `wave`/`excited` (oturum geçişleri), `writing` (kapanış notu kutusu) ve duygu tepkileri `giggle, love, laugh, cry, scared, awe`. 4.18.0'dan itibaren ayrıca yaşam (`drink_tea, eat_simit, sip_ayran, crack_seeds, shiver`), küsme (`sulk_back, sulk_cheeks`), solma (`wilt_1..3, recover_perk`, isteğe bağlı) ve oyun sahneleri (`play_hopscotch_scene, play_rope_scene`) bağlıdır. 4.19.0'dan itibaren kenardan bakma (`peek_bottom`) da bağlıdır (`peek_left/right` kullanılmaz). 4.20.0'dan itibaren masa ritüeli bağlıdır: `push_walk_l/r`, `working`, `working_glasses`, `jump_air`, `idle` (sahne mantığı `mascot/ritual.py`) ve propları `desk_front`, `chair_back`, `book` (3 kare), `mat`, `sparkle`. Oyun sahneleri 128 px genişliğinde kare kullanır (manifest `frame_w`); katman proplari `assets/pear/props/` altındadır. Kaynak sprite şeritleri `assets/pear/sprites/` altındadır.

| Animasyon | Kare | FPS | Açıklama |
|---|---:|---:|---|
| `walk` | 48 | 24 | Rahat, sallanan yürüyüş (2 adım döngüsü ×2) |
| `run` | 24 | 24 | Koşma: öne eğik, zıplayan adımlar, yaprak geriye akar |
| `hop` | 24 | 24 | Neşeli sıçrayarak ilerleme |
| `turn` | 19 | 24 | Dönüş: sağdan sola (ayna ile soldan sağa) |
| `face_front` | 12 | 24 | Yürüyüşten karşıya dönüş |
| `face_side` | 12 | 24 | Karşıdan yürüme yönüne dönüş |
| `skid` | 14 | 24 | Koşudan frenleme/kayma |
| `jump_up` | 14 | 24 | Zıplama: çömelme + fırlama |
| `jump_air` | 12 | 24 | Havada yükselme/asılı kalma |
| `fall` | 12 | 24 | Düşme: gözler iri, kollar havada, yaprak yukarı savrulur |
| `glide` | 36 | 24 | Yaprak pervane gibi dönerek yavaş süzülme |
| `land_soft` | 20 | 24 | Yumuşak iniş: squash, jöle gibi toparlanma |
| `land_hard` | 43 | 24 | Sert iniş: ezilme, dönen yıldızlar, sersemleme, kendine gelme |
| `grab` | 11 | 24 | Tutulunca: şaşırma, saptan kaldırılma |
| `dragged` | 36 | 24 | Saptan sarkma: ayaklar sallanır |
| `dragged_r` | 29 | 24 | Sağa sürüklerken gövde geride sallanır |
| `dragged_l` | 29 | 24 | Sola sürüklerken gövde geride sallanır |
| `dragged_resist` | 14 | 24 | Uzun tutulunca: debelenme, kızgın kaşlar |
| `thrown` | 14 | 24 | Fırlatılmış: takla atar |
| `sit` | 96 | 24 | Rahat oturma (nefes + göz kırpma) |
| `sit_down` | 17 | 24 | Oturma geçişi |
| `stand_up` | 17 | 24 | Ayağa kalkış |
| `ledge_sit` | 96 | 24 | Pencere kenarında ayak sallayarak oturma |
| `climb` | 48 | 24 | Duvara tırmanma (sağ duvar; yürüyüş döngüsü 90° döndürülmüş) |
| `climb_idle` | 96 | 24 | Duvarda dinlenme/etrafa bakma |
| `ceil_walk` | 48 | 24 | Tavanda ters yürüme |
| `ceil_idle` | 96 | 24 | Tavanda ters durup etrafa bakma |
| `idle` | 96 | 24 | Nefes alma, göz kırpma, yaprak sallanması, kısa bakış |
| `gaze_l` | 48 | 24 | Bakış (-1,0) — nefes fazı idle ile eş |
| `gaze_r` | 48 | 24 | Bakış (1,0) — nefes fazı idle ile eş |
| `gaze_u` | 48 | 24 | Bakış (0,1) — nefes fazı idle ile eş |
| `gaze_d` | 48 | 24 | Bakış (0,-1) — nefes fazı idle ile eş |
| `gaze_ul` | 48 | 24 | Bakış (-1,1) — nefes fazı idle ile eş |
| `gaze_ur` | 48 | 24 | Bakış (1,1) — nefes fazı idle ile eş |
| `gaze_dl` | 48 | 24 | Bakış (-1,-1) — nefes fazı idle ile eş |
| `gaze_dr` | 48 | 24 | Bakış (1,-1) — nefes fazı idle ile eş |
| `idle_look` | 96 | 24 | Başı çevirerek etrafa bakınma |
| `idle_stretch` | 72 | 24 | Esneme: kollar yukarı, ayak ucunda yükselme |
| `idle_yawn` | 62 | 24 | Esneyip gözleri sulanır |
| `idle_hum` | 96 | 24 | Mırıldanma: notalar yükselir, yaprak ritimle sallanır |
| `idle_dance` | 72 | 24 | Küçük dans: ritme göre zıplama ve kol sallama |
| `idle_bored` | 72 | 24 | Sıkılma: iç çekme, göz devirme |
| `idle_shake` | 34 | 24 | Üstünü silkeleme |
| `idle_sneeze` | 62 | 24 | Yaprak gıdıklar, hapşırık |
| `idle_sunbathe` | 96 | 24 | Güneşlenme: yaprak açılır, gözler kapalı, mutlu |
| `poke` | 19 | 24 | Dürtülünce ezilir, şaşırır, toparlanır |
| `poke2` | 24 | 24 | Tıklanınca neşeli zıplama |
| `petted` | 36 | 24 | Sevilince: gözler kapanır, kalpler çıkar |
| `happy_hover` | 36 | 24 | Fare üzerindeyken mutlu minik zıplamalar |
| `shy` | 58 | 24 | Utangaç: eller yüzde, yanaklar pembe, kaçamak bakış |
| `grumpy` | 48 | 24 | Huysuz: yanaklar şişer, buharlı surat, ayak vurma |
| `wave` | 41 | 24 | El sallayarak selam |
| `curious` | 48 | 24 | Merak: yana eğilip fareye bakar |
| `alert` | 17 | 24 | Dikkat kesilme (ünlem, tüyler diken diken) |
| `sleepy` | 72 | 24 | Uykulu: göz kapakları ağırlaşır, kafa sallanır |
| `fall_asleep` | 58 | 24 | Uykuya dalma: oturur, gözler kapanır, Z’ler başlar |
| `sleep` | 96 | 24 | Derin uyku: yavaş nefes, kıvrılmış yaprak, yükselen Z’ler |
| `sleep_dream` | 96 | 24 | Rüya: düşünce balonunda kalp/yıldız, hafif kıpırdanma |
| `wake_up` | 58 | 24 | Uyanma: gerinme, esneme, göz ovuşturma, “günaydın” |
| `thinking` | 72 | 24 | Düşünüyor: gözler yukarı-yana, düşünce balonunda dalgalanan noktalar |
| `thinking_deep` | 96 | 24 | Derin düşünme: gözler kapalı, el çenede, yaprak yavaş döner, kıvılcımlar |
| `research` | 72 | 24 | Araştırma: büyüteçle tarar, gözler büyüteci izler |
| `search_web` | 48 | 24 | Web araması: yaprak anten gibi dikilir, sinyal dalgaları yayar |
| `writing` | 72 | 24 | Yazıyor: belgede satırlar belirir, kol karalar |
| `coding` | 48 | 24 | Kod yazıyor: dizüstü ekranı, hızlı tuş vuruşları |
| `working` | 48 | 24 | Çalışıyor (araç kullanımı): dönen dişli, kararlı yüz |
| `approval` | 72 | 24 | Onay bekliyor: ✓ ve ✗ kartlarını tutar, size bakar |
| `attention` | 36 | 24 | Dikkat çekme: zıplar, el sallar, büyük ünlem |
| `done` | 72 | 24 | İş bitti: sevinç zıplaması, konfeti, ✓ |
| `error` | 77 | 24 | Hata: şok, titreme, ter damlası, “?” |
| `sad` | 96 | 24 | Üzgün bekleme: sarkık yaprak, buğulu gözler, damlayan gözyaşı |
| `compact` | 38 | 24 | Bağlam sıkıştırma: gövde pres altında sıkışıp açılır |
| `cheer` | 24 | 24 | Neşe döngüsü: arka arkaya sevinç zıplamaları |
