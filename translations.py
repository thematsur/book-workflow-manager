"""Build localized UI pages from the Russian source template."""
import json
import base64
from pathlib import Path
import re
from functools import lru_cache
import sys

# Russian | English | Azerbaijani | Turkish. Only application-owned text.
ROWS = """Выбран неподходящий или пустой файл.|Invalid or empty file.|Yanlış və ya boş fayl.|Geçersiz veya boş dosya.
Корневая папка недоступна. Подключите диск или выберите её снова.|Root folder unavailable. Connect the drive or select it again.|Əsas qovluq əlçatan deyil. Diski qoşun və ya yenidən seçin.|Ana klasöre erişilemiyor. Diski bağlayın veya yeniden seçin.
Сначала выберите корневую папку библиотеки.|Choose a library folder first.|Əvvəlcə kitabxana qovluğunu seçin.|Önce kütüphane klasörünü seçin.
Папка не найдена. Обновите каталог.|Folder not found. Refresh the catalog.|Qovluq tapılmadı. Kataloqu yeniləyin.|Klasör bulunamadı. Kataloğu yenileyin.
Папка с таким названием уже существует.|Folder with this name already exists.|Bu adda qovluq artıq mövcuddur.|Bu adlı klasör zaten var.
Недопустимое имя|Invalid name|Yanlış ad|Geçersiz ad
Слишком длинное имя|Name too long|Ad çox uzundur|Ad çok uzun
Неизвестный тип файла.|Unknown file type.|Naməlum fayl növü.|Bilinmeyen dosya türü.
Файл отсутствует или найдено несколько вариантов.|File missing or multiple versions found.|Fayl yoxdur və ya bir neçə variant tapılıb.|Dosya eksik veya birden çok seçenek var.
Несколько файлов этого типа. Сначала устраните неоднозначность.|Multiple files of this type. Resolve ambiguity first.|Bu növdə bir neçə fayl var. Əvvəlcə dəqiqləşdirin.|Bu türden birden çok dosya var. Önce belirsizliği giderin.
Файл уже существует. Подтвердите замену.|File already exists. Confirm replacement.|Fayl artıq mövcuddur. Əvəz edilməsini təsdiqləyin.|Dosya zaten var. Değiştirmeyi onaylayın.
Введите непустое описание до 1 МБ.|Enter a nonempty description up to 1 MB.|1 MB-a qədər boş olmayan təsvir daxil edin.|1 MB boyutuna kadar boş olmayan açıklama girin.
Сначала настройте подключение.|Configure the connection first.|Əvvəlcə bağlantını qurun.|Önce bağlantıyı yapılandırın.
Разрешён только publishable или legacy anon ключ. Не используйте service_role.|Only publishable or legacy anon keys are allowed. Do not use service_role.|Yalnız publishable və ya legacy anon açarı icazəlidir. service_role istifadə etməyin.|Yalnızca publishable veya legacy anon anahtarları kullanılabilir. service_role kullanmayın.
Разрешён только publishable или legacy anon ключ.|Only publishable or legacy anon keys are allowed.|Yalnız publishable və ya legacy anon açarı icazəlidir.|Yalnızca publishable veya legacy anon anahtarları kullanılabilir.
Укажите HTTPS Project URL вида https://project.supabase.co.|Enter an HTTPS Project URL like https://project.supabase.co.|https://project.supabase.co formasında HTTPS Project URL daxil edin.|https://project.supabase.co biçiminde HTTPS Project URL girin.
Некорректное имя представления.|Invalid view name.|Yanlış görünüş adı.|Geçersiz görünüm adı.
Не распознан EPUB.|Invalid EPUB.|EPUB tanınmadı.|EPUB tanınmadı.
Не найден файл пакета EPUB.|EPUB package file not found.|EPUB paket faylı tapılmadı.|EPUB paket dosyası bulunamadı.
Зашифрованный EPUB не поддерживается.|Encrypted EPUB is not supported.|Şifrələnmiş EPUB dəstəklənmir.|Şifreli EPUB desteklenmez.
Подписанный EPUB не изменяется.|Signed EPUB is not modified.|İmzalı EPUB dəyişdirilmir.|İmzalı EPUB değiştirilmez.
Выберите корректную JPEG-обложку до 30 МБ.|Choose a valid JPEG cover up to 30 MB.|30 MB-a qədər düzgün JPEG üz qabığı seçin.|30 MB boyutuna kadar geçerli JPEG kapak seçin.
Необязательный|Optional|Könüllü|İsteğe bağlı
Папка библиотеки|Library folder|Kitabxana qovluğu|Kütüphane klasörü
Не выбрана|Not selected|Seçilməyib|Seçilmedi
Выбрать папку|Choose folder|Qovluq seç|Klasör seç
Каталог и подготовка книг|Book catalog and preparation|Kitab kataloqu və hazırlıq|Kitap kataloğu ve hazırlık
Каталог|Catalog|Kataloq|Katalog
Языки и категории|Languages and categories|Dillər və kateqoriyalar|Diller ve kategoriler
Авторы|Authors|Müəlliflər|Yazarlar
Выбрать автора|Choose author|Müəllif seç|Yazar seç
Язык / категория|Language / category|Dil / kateqoriya|Dil / kategori
Интеграции|Integrations|İnteqrasiyalar|Entegrasyonlar
Синхронизировать|Sync|Sinxronlaşdır|Eşitle
Экспорт сведений|Export metadata|Məlumatları ixrac et|Bilgileri dışa aktar
Импорт сведений|Import metadata|Məlumatları idxal et|Bilgileri içe aktar
Оформление|Appearance|Görünüş|Görünüm
Демонстрационный режим. Для изменения локальных файлов запустите приложение на Mac.|Demo mode. Launch the Mac app to edit local files.|Nümayiş rejimi. Yerli faylları dəyişmək üçün Mac tətbiqini açın.|Demo modu. Yerel dosyaları düzenlemek için Mac uygulamasını açın.
Все книги|All books|Bütün kitablar|Tüm kitaplar
Обновить|Refresh|Yenilə|Yenile
Книга|Book|Kitab|Kitap
Всего|Total|Cəmi|Toplam
Готовы|Ready|Hazır|Hazır
Не готовы|Incomplete|Hazır deyil|Hazır değil
На сайте|On website|Saytda|Sitede
Готовы, не найдены|Ready, not found|Hazır, tapılmayıb|Hazır, bulunamadı
Требуют сверки|Need review|Yoxlama tələb edir|Kontrol gerekli
Название или автор|Title or author|Ad və ya müəllif|Başlık veya yazar
Поиск|Search|Axtarış|Ara
Автор|Author|Müəllif|Yazar
Все авторы|All authors|Bütün müəlliflər|Tüm yazarlar
Отсутствующий файл|Missing file|Çatışmayan fayl|Eksik dosya
Все форматы|All formats|Bütün formatlar|Tüm biçimler
Приоритет|Priority|Prioritet|Öncelik
Высокий|High|Yüksək|Yüksek
Обычный|Normal|Adi|Normal
Низкий|Low|Aşağı|Düşük
Сортировка|Sort|Sıralama|Sıralama
По названию|By title|Ada görə|Başlığa göre
По автору|By author|Müəllifə görə|Yazara göre
По готовности|By readiness|Hazırlığa görə|Hazırlığa göre
По приоритету|By priority|Prioritetə görə|Önceliğe göre
Последние изменения|Recently modified|Son dəyişikliklər|Son değişiklikler
Таблица|Table|Cədvəl|Tablo
Галерея|Gallery|Qalereya|Galeri
Сбросить фильтры|Reset filters|Filtrləri sıfırla|Filtreleri sıfırla
Сброс|Reset|Sıfırla|Sıfırla
Сайт не подключён|No website connected|Sayt qoşulmayıb|Site bağlanmadı
Назад|Back|Geri|Geri
Вперёд|Next|İrəli|İleri
Карточка книги|Book details|Kitab məlumatları|Kitap ayrıntıları
Открыть папку|Open folder|Qovluğu aç|Klasörü aç
Изменить ширину боковой панели|Resize sidebar|Yan panelin enini dəyiş|Kenar çubuğunu boyutlandır
Изменить ширину карточки|Resize details|Məlumat panelinin enini dəyiş|Ayrıntıları boyutlandır
Оригинал PDF|Original PDF|Orijinal PDF|Orijinal PDF
Редактируемый текст|Editable text|Redaktə edilən mətn|Düzenlenebilir metin
Электронная книга|E-book|Elektron kitab|E-kitap
Обложка|Cover|Üz qabığı|Kapak
Мокап для сайта|Website mockup|Sayt üçün mokap|Site maketi
Описание|Description|Təsvir|Açıklama
Готовые|Ready|Hazır|Hazır
В процессе|In progress|Hazırlanır|Hazırlanıyor
Опубликованные|Published|Dərc edilib|Yayınlananlar
Готовы, не найдены на сайте|Ready, not on website|Hazır, saytda yoxdur|Hazır, sitede yok
Возможные дубликаты|Possible duplicates|Mümkün dublikatlar|Olası kopyalar
Не проверены|Unchecked|Yoxlanmayıb|Kontrol edilmedi
Опубликовано|Published|Dərc edilib|Yayınlandı
Сверить|Review|Yoxla|Kontrol et
Не найдено|Not found|Tapılmayıb|Bulunamadı
Не проверено|Unchecked|Yoxlanmayıb|Kontrol edilmedi
Ошибка|Error|Xəta|Hata
МБ|MB|MB|MB
КБ|KB|KB|KB
Б|B|B|B
Подтвердить|Confirm|Təsdiqlə|Onayla
Отмена|Cancel|Ləğv et|İptal
Продолжить|Continue|Davam et|Devam et
Несохранённое описание|Unsaved description|Saxlanmamış təsvir|Kaydedilmemiş açıklama
Закрыть карточку без сохранения изменений?|Close details without saving changes?|Dəyişiklikləri saxlamadan bağlayaq?|Değişiklikleri kaydetmeden kapatılsın mı?
Закрыть|Close|Bağla|Kapat
из|of|/|/
книг|books|kitab|kitap
Сайт|Website|Sayt|Site
Некоторые папки не удалось прочитать|Some folders could not be read|Bəzi qovluqlar oxunmadı|Bazı klasörler okunamadı
Обновите доступ|Restore access|Girişi yeniləyin|Erişimi yenileyin
Выберите папку библиотеки|Choose the library folder|Kitabxana qovluğunu seçin|Kütüphane klasörünü seçin
Нет подходящих книг|No matching books|Uyğun kitab yoxdur|Eşleşen kitap yok
Папка пока пуста|Folder is empty|Qovluq boşdur|Klasör henüz boş
Выберите общую папку, внутри которой находятся папки языков, категорий и книг. Никаких файлов копироваться не будет.|Choose the root containing language, category and book folders. No files will be copied.|Dil, kateqoriya və kitab qovluqlarının olduğu əsas qovluğu seçin. Fayllar kopyalanmayacaq.|Dil, kategori ve kitap klasörlerinin bulunduğu ana klasörü seçin. Dosyalar kopyalanmaz.
Попробуйте изменить фильтры|Try changing the filters|Filtrləri dəyişməyə çalışın|Filtreleri değiştirmeyi deneyin
Создайте языки, категории и карточки книг или выберите другую папку|Create languages, categories and books, or choose another folder|Dil, kateqoriya və kitab yaradın və ya başqa qovluq seçin|Dil, kategori ve kitap oluşturun veya başka klasör seçin
Книга / автор|Book / author|Kitab / müəllif|Kitap / yazar
Язык|Language|Dil|Dil
Готовность|Readiness|Hazırlıq|Hazırlık
Есть замечания|Has warnings|Qeydlər var|Uyarılar var
Автор не указан|No author specified|Müəllif göstərilməyib|Yazar belirtilmedi
Каталог обновлён|Catalog refreshed|Kataloq yeniləndi|Katalog yenilendi
Выберите книгу|Select a book|Kitab seçin|Kitap seçin
Здесь будут обложка, файлы и описание|Cover, files and description will appear here|Üz qabığı, fayllar və təsvir burada görünəcək|Kapak, dosyalar ve açıklama burada görünür
Мокап|Mockup|Mokap|Maket
Изменить название|Edit title|Adı dəyiş|Başlığı düzenle
Заменить|Replace|Əvəz et|Değiştir
Добавить|Add|Əlavə et|Ekle
В EPUB обнаружена обложка|EPUB has a cover|EPUB-da üz qabığı var|EPUB içinde kapak var
В EPUB обложка не обнаружена|No cover in EPUB|EPUB-da üz qabığı yoxdur|EPUB içinde kapak yok
обязательных файлов · KC и OPF не учитываются|required files · KC and OPF ignored|məcburi fayl · KC və OPF nəzərə alınmır|zorunlu dosya · KC ve OPF sayılmaz
Файлы книги|Book files|Kitab faylları|Kitap dosyaları
На исходном диске|Original location|İlkin yerdə|Orijinal konum
Несколько вариантов|Multiple versions|Bir neçə variant|Birden fazla seçenek
Не найден|Missing|Tapılmayıb|Bulunamadı
Открыть|Open|Aç|Aç
Проверить|Review|Yoxla|Kontrol et
Возможный дубликат книги|Possible duplicate book|Mümkün kitab dublikatı|Olası kitap kopyası
Сохранить|Save|Saxla|Kaydet
Напишите 2–3 предложения о книге|Write 2–3 sentences about the book|Kitab haqqında 2–3 cümlə yazın|Kitap hakkında 2–3 cümle yazın
Создаётся или обновляется TXT прямо в папке книги|TXT is created or updated in the book folder|TXT birbaşa kitab qovluğunda yaradılır və ya yenilənir|TXT doğrudan kitap klasöründe oluşturulur veya güncellenir
Публикация|Publication|Dərc|Yayın
Сопоставить с сайтом|Match with website|Saytla uyğunlaşdır|Siteyle eşleştir
Точного совпадения в последнем успешно загруженном каталоге нет|No exact match in the last synced catalog|Son sinxron kataloqda dəqiq uyğunluq yoxdur|Son eşitlenen katalogda tam eşleşme yok
Сначала подключите опубликованный каталог|Connect the online catalog first|Əvvəlcə onlayn kataloqu qoşun|Önce çevrimiçi kataloğu bağlayın
Состояние по последней синхронизации|Status from last sync|Son sinxronlaşdırma vəziyyəti|Son eşitleme durumu
Вставить обложку в EPUB?|Embed cover in EPUB?|Üz qabığı EPUB-a əlavə edilsin?|Kapak EPUB içine eklensin mi?
JPG будет встроен в существующий EPUB. Файл заменится только после проверки нового архива.|JPG will be embedded in the existing EPUB. Replacement occurs only after validation.|JPG mövcud EPUB-a əlavə ediləcək. Fayl yalnız yoxlamadan sonra əvəz edilir.|JPG mevcut EPUB içine eklenir. Dosya yalnızca doğrulama sonrasında değiştirilir.
Вставить|Embed|Daxil et|Yerleştir
Обложка встроена|Cover embedded|Üz qabığı əlavə edildi|Kapak yerleştirildi
Описание не может быть пустым|Description cannot be empty|Təsvir boş ola bilməz|Açıklama boş olamaz
Описание сохранено в TXT|Description saved in TXT|Təsvir TXT-də saxlanıldı|Açıklama TXT dosyasına kaydedildi
Приоритет сохранён|Priority saved|Prioritet saxlanıldı|Öncelik kaydedildi
Заменить готовый файл|Replace existing file|Hazır faylı əvəz et|Hazır dosyayı değiştir
Добавить готовый файл|Add prepared file|Hazır fayl əlavə et|Hazır dosya ekle
будет|will be| | 
скопирован вместо выбранного файла|copied over the selected file|seçilmiş faylın yerinə kopyalanacaq|seçilen dosyanın üzerine kopyalanacak
скопирован в папку этой книги|copied into this book folder|bu kitabın qovluğuna kopyalanacaq|bu kitap klasörüne kopyalanacak
под её названием. Исходный файл останется на месте|with the book name. The source file is retained|kitabın adı ilə. İlkin fayl yerində qalacaq|kitap adıyla. Kaynak dosya korunur
Файл сохранён в папке книги|File saved in book folder|Fayl kitab qovluğunda saxlanıldı|Dosya kitap klasörüne kaydedildi
Переименование книги|Rename book|Kitabın adını dəyiş|Kitabı yeniden adlandır
Название|Title|Ad|Başlık
Программа покажет список изменений. Папка KC и дополнительные файлы не будут переименованы|Preview changes first. KC folders and unrelated files are not renamed|Dəyişikliklər əvvəlcə göstəriləcək. KC qovluğu və əlaqəsiz fayllar dəyişməyəcək|Önce değişiklikler gösterilir. KC klasörü ve ilgisiz dosyalar yeniden adlandırılmaz
Папка|Folder|Qovluq|Klasör
Связанные файлы|Related files|Əlaqəli fayllar|İlgili dosyalar
Нет изменений|No changes|Dəyişiklik yoxdur|Değişiklik yok
Подтвердить переименование|Confirm rename|Ad dəyişikliyini təsdiqlə|Yeniden adlandırmayı onayla
Переименовать|Rename|Adı dəyiş|Yeniden adlandır
Название изменено|Title updated|Ad dəyişdirildi|Başlık güncellendi
Новая книга|New book|Yeni kitab|Yeni kitap
Категория|Category|Kateqoriya|Kategori
Название книги|Book title|Kitabın adı|Kitap başlığı
Имя автора|Author name|Müəllifin adı|Yazar adı
Будет создана папка «Название - Автор»|A folder «Title - Author» will be created|«Ad - Müəllif» qovluğu yaradılacaq|«Başlık - Yazar» klasörü oluşturulur
Создать|Create|Yarat|Oluştur
Укажите название|Enter a title|Adı daxil edin|Başlığı girin
Папка книги создана|Book folder created|Kitab qovluğu yaradıldı|Kitap klasörü oluşturuldu
Язык или категория|Language or category|Dil və ya kateqoriya|Dil veya kategori
Операция|Action|Əməliyyat|İşlem
Новая категория|New category|Yeni kateqoriya|Yeni kategori
Новый язык|New language|Yeni dil|Yeni dil
Название папки|Folder name|Qovluğun adı|Klasör adı
Введите название|Enter name|Ad daxil edin|Ad girin
Папка будет создана в выбранной библиотеке|Folder will be created in the selected library|Qovluq seçilmiş kitabxanada yaradılacaq|Klasör seçilen kütüphanede oluşturulur
Папка создана|Folder created|Qovluq yaradıldı|Klasör oluşturuldu
Используется только GET-запрос к подготовленному представлению опубликованных книг. Доступ к остальным таблицам не нужен. Файлы и локальные пути не передаются.|Only GET requests to a published-books view are used. No other table access is needed. Files and local paths are not uploaded.|Yalnız dərc edilmiş kitabların görünüşünə GET sorğusu göndərilir. Digər cədvəllərə giriş lazım deyil. Fayllar və yerli yollar göndərilmir.|Yalnızca yayımlanmış kitaplar görünümüne GET isteği yapılır. Diğer tablolar gerekmez. Dosyalar ve yerel yollar gönderilmez.
Ключ уже сохранён; введите для изменения|Key saved; enter to change|Açar saxlanılıb; dəyişmək üçün daxil edin|Anahtar kayıtlı; değiştirmek için girin
Представление опубликованных книг|Published books view|Dərc edilmiş kitabların görünüşü|Yayımlanan kitaplar görünümü
Ожидаются поля id, title, author, language. Не используйте service_role или секретный ключ.|Fields required: id, title, author, language. Do not use service_role or secret keys.|Tələb olunan sahələr: id, title, author, language. service_role və gizli açardan istifadə etməyin.|Gerekli alanlar: id, title, author, language. service_role veya gizli anahtar kullanmayın.
Синхронизировать каждые 15 минут|Sync every 15 minutes|15 dəqiqədən bir sinxronlaşdır|15 dakikada bir eşitle
Проверить подключение|Test connection|Bağlantını yoxla|Bağlantıyı test et
Опубликованный каталог обновлён|Online catalog refreshed|Onlayn kataloq yeniləndi|Çevrimiçi katalog yenilendi
Подтверждено|Confirmed|Təsdiqləndi|Onaylandı
Сопоставление с онлайн-каталогом|Match with online catalog|Onlayn kataloqla uyğunlaşdırma|Çevrimiçi katalogla eşleştir
Поиск на сайте|Search website|Saytda axtar|Sitede ara
Выберите опубликованную книгу при совпадении издания и языка|Select the published book with matching edition and language|Nəşr və dil uyğun olduqda dərc edilmiş kitabı seçin|Baskı ve dil eşleştiğinde yayımlanmış kitabı seçin
Снять привязку|Unlink|Əlaqəni kəs|Bağlantıyı kaldır
Совпадений нет|No matches|Uyğunluq yoxdur|Eşleşme yok
Книга сопоставлена|Book matched|Kitab uyğunlaşdırıldı|Kitap eşleştirildi
Привязка снята|Link removed|Əlaqə silindi|Bağlantı kaldırıldı
Поиск автора|Find author|Müəllif axtarışı|Yazar ara
Тема|Theme|Mövzu|Tema
Системная|System|Sistem|Sistem
Светлая|Light|Açıq|Açık
Тёмная|Dark|Tünd|Koyu
Сведения каталога экспортированы|Catalog metadata exported|Kataloq məlumatları ixrac edildi|Katalog bilgileri dışa aktarıldı
Приоритеты и подтверждённые сопоставления будут восстановлены для совпадающих локальных папок. Файлы книг не изменятся.|Priorities and confirmed links will be restored for matching folders. Book files remain unchanged.|Prioritetlər və təsdiqlənmiş əlaqələr uyğun qovluqlar üçün bərpa ediləcək. Kitab faylları dəyişməyəcək.|Öncelikler ve onaylanmış bağlantılar eşleşen klasörlere geri yüklenir. Kitap dosyaları değişmez.
Импортировать|Import|İdxal et|İçe aktar
Восстановлено записей|Records restored|Bərpa edilmiş qeydlər|Geri yüklenen kayıtlar
Нет|No|Yoxdur|Yok
Демонстрационная библиотека|Demo library|Nümunə kitabxana|Örnek kütüphane
Функция доступна только в версии macOS.|This feature requires the macOS app.|Bu funksiya yalnız macOS tətbiqində mövcuddur.|Bu özellik macOS uygulamasını gerektirir.
Обязательные форматы|Required formats|Məcburi formatlar|Zorunlu biçimler
Язык интерфейса|Interface language|İnterfeys dili|Arayüz dili
Проверить обновления|Check for updates|Yeniləmələri yoxla|Güncellemeleri kontrol et
Название сайта|Website name|Saytın adı|Site adı
Отключить|Disconnect|Ayır|Bağlantıyı kes
Отключить сайт?|Disconnect website?|Sayt ayrılsın?|Site bağlantısı kesilsin mi?
Будет очищена только локальная связь с сайтом.|Only the local website connection will be cleared.|Yalnız saytla yerli əlaqə silinəcək.|Yalnızca yerel site bağlantısı kaldırılır.
Готовность рассчитывается по выбранным форматам. KC и OPF не учитываются.|Readiness uses the selected formats. KC and OPF are ignored.|Hazırlıq seçilmiş formatlara görə hesablanır. KC və OPF nəzərə alınmır.|Hazırlık seçilen biçimlere göre hesaplanır. KC ve OPF sayılmaz.
Дополнительные расширения (через запятую)|Extra extensions (comma-separated)|Əlavə uzantılar (vergüllə)|Ek uzantılar (virgülle)
Настройки сохранены|Settings saved|Parametrlər saxlanıldı|Ayarlar kaydedildi
Установлена последняя версия|You have the latest version|Son versiya quraşdırılıb|En güncel sürüm yüklü
Доступна версия|Version available:|Yeni versiya:|Yeni sürüm:
Обновление будет скачано из GitHub. Книги и каталог сохранятся. Программа закроется для установки.|The update will download from GitHub. Books and catalog are preserved. The app will close to install.|Yeniləmə GitHub-dan endiriləcək. Kitablar və kataloq saxlanacaq. Tətbiq quraşdırma üçün bağlanacaq.|Güncelleme GitHub üzerinden indirilir. Kitaplar ve katalog korunur. Uygulama kurulum için kapanır.
Установить|Install|Quraşdır|Kur
Загрузка обновления|Downloading update|Yeniləmə endirilir|Güncelleme indiriliyor
Пустой файл|Empty file|Boş fayl|Boş dosya
Не обнаружен заголовок PDF|PDF header missing|PDF başlığı yoxdur|PDF başlığı yok
Необычный заголовок DOC|Unusual DOC header|Qeyri-adi DOC başlığı|Alışılmadık DOC başlığı
DOCX не содержит word/document.xml|DOCX lacks word/document.xml|DOCX-də word/document.xml yoxdur|DOCX içinde word/document.xml yok
Не обнаружена сигнатура JPEG|JPEG signature missing|JPEG imzası yoxdur|JPEG imzası yok
Не обнаружена сигнатура PNG|PNG signature missing|PNG imzası yoxdur|PNG imzası yok
Не удалось прочитать структуру файла|Cannot read file structure|Fayl quruluşu oxunmadı|Dosya yapısı okunamadı
несколько файлов|multiple files|bir neçə fayl|birden fazla dosya
имя отличается от папки|name differs from folder|ad qovluqdan fərqlənir|ad klasörden farklı
Несколько TXT-файлов. Сначала устраните неоднозначность.|Several TXT files. Resolve ambiguity first.|Bir neçə TXT faylı. Əvvəlcə dəqiqləşdirin.|Birden fazla TXT dosyası. Önce belirsizliği giderin.
TXT слишком большой для встроенного редактора.|TXT too large for the editor.|TXT redaktor üçün çox böyükdür.|TXT düzenleyici için çok büyük.
TXT не в UTF-8. Откройте исходный файл в редакторе.|TXT is not UTF-8. Open it in a text editor.|TXT UTF-8 deyil. Mətn redaktorunda açın.|TXT UTF-8 değil. Metin düzenleyicide açın.
Выберите общую папку с папками языков|Choose the root containing language folders|Dil qovluqlarının olduğu əsas qovluğu seçin|Dil klasörlerini içeren ana klasörü seçin
Выберите готовый файл|Choose prepared file|Hazır faylı seçin|Hazır dosyayı seçin
Выберите резервную копию сведений|Choose metadata backup|Məlumatların ehtiyat nüsxəsini seçin|Bilgi yedeğini seçin
Сохранить резервную копию сведений каталога|Save catalog metadata backup|Kataloq məlumatlarının ehtiyat nüsxəsini saxla|Katalog bilgileri yedeğini kaydet
Выйти из Book Workflow Manager|Quit Book Workflow Manager|Book Workflow Manager-dən çıx|Book Workflow Manager uygulamasından çık
Правка|Edit|Redaktə|Düzenle
Отменить|Undo|Geri al|Geri al
Повторить|Redo|Təkrarla|Yinele
Вырезать|Cut|Kəs|Kes
Копировать|Copy|Kopyala|Kopyala
Выделить всё|Select all|Hamısını seç|Tümünü seç
Не найден интерфейс программы.|Application interface not found.|Tətbiq interfeysi tapılmadı.|Uygulama arayüzü bulunamadı.
Не найден модуль обработки файлов.|File processing module not found.|Fayl emalı modulu tapılmadı.|Dosya işleme modülü bulunamadı.
Python 3 не найден. Повторите установку.|Python 3 not found. Reinstall the app.|Python 3 tapılmadı. Yenidən quraşdırın.|Python 3 bulunamadı. Yeniden kurun.
Модуль обработки вернул неверный ответ.|Invalid response from backend.|Modul yanlış cavab verdi.|Arka uç geçersiz yanıt verdi.
Не удалось открыть файл или папку.|Could not open file or folder.|Fayl və ya qovluq açıla bilmədi.|Dosya veya klasör açılamadı.
Неизвестный формат.|Unknown format.|Naməlum format.|Bilinmeyen biçim.
Нет данных.|No data.|Məlumat yoxdur.|Veri yok.
Выберите хотя бы один обязательный формат (не более 20).|Select 1–20 required formats.|1–20 məcburi format seçin.|1–20 zorunlu biçim seçin.
Недопустимый формат|Invalid format|Yanlış format|Geçersiz biçim
Открыть установщик не удалось.|Could not launch installer.|Quraşdırıcı açıla bilmədi.|Kurulum başlatılamadı.
Пример краткого описания книги.|Example book description.|Nümunə kitab təsviri.|Örnek kitap açıklaması.
Учебная книга|Sample textbook|Nümunə dərslik|Örnek ders kitabı
Пример|Example|Nümunə|Örnek
Литература|Literature|Ədəbiyyat|Edebiyat
Требуют проверки|Need attention|Yoxlama tələb edir|Kontrol gerekiyor
Замечания|Issues|İradlar|Uyarılar
Имя отличается от папки|Name differs from folder|Ad qovluqdan fərqlənir|Ad klasörden farklı
Несколько файлов|Multiple files|Bir neçə fayl|Birden çok dosya
обязательный файл отсутствует|required file missing|məcburi fayl yoxdur|zorunlu dosya eksik
Автор не указан в названии папки|Author missing from folder name|Qovluq adında müəllif göstərilməyib|Klasör adında yazar belirtilmemiş
Не найден завершающий маркер PDF|PDF end marker not found|PDF son işarəsi tapılmadı|PDF bitiş işareti bulunamadı
В EPUB не обнаружена обозначенная обложка|No marked EPUB cover detected|EPUB-da işarələnmiş üz qabığı tapılmadı|EPUB içinde işaretlenmiş kapak bulunamadı
Не удалось прочитать структуру EPUB|Could not read EPUB structure|EPUB strukturu oxunmadı|EPUB yapısı okunamadı
Описание пустое|Description is empty|Təsvir boşdur|Açıklama boş
Проверка файлов|Checking files|Fayllar yoxlanılır|Dosyalar kontrol ediliyor
Сначала закройте открытое окно|Close the open dialog first|Əvvəlcə açıq pəncərəni bağlayın|Önce açık pencereyi kapatın
Сначала подключите сайт|Connect a website first|Əvvəlcə saytı qoşun|Önce siteyi bağlayın
Сведения каталога будут восстановлены для совпадающих локальных папок. Файлы книг не изменятся.|Catalog information will be restored for matching local folders. Book files will remain unchanged.|Uyğun yerli qovluqların kataloq məlumatları bərpa olunacaq. Kitab faylları dəyişməyəcək.|Eşleşen yerel klasörlerin katalog bilgileri geri yüklenecek. Kitap dosyaları değişmeyecek.
О программе|About|Proqram haqqında|Hakkında
Добавить книгу|Add book|Kitab əlavə et|Kitap ekle
Обновить каталог|Refresh catalog|Kataloqu yenilə|Kataloğu yenile
Добавить язык или категорию|Add language or category|Dil və ya kateqoriya əlavə et|Dil veya kategori ekle
Репозиторий GitHub|GitHub repository|GitHub repozitoriyası|GitHub deposu
Локальное хранение и открытый исходный код.|Local storage and open source.|Yerli yaddaş və açıq mənbə kodu.|Yerel depolama ve açık kaynak.
Настройки|Settings|Parametrlər|Ayarlar
Помощь|Help|Kömək|Yardım
Файл|File|Fayl|Dosya
Категория не выбрана|Category not selected|Kateqoriya seçilməyib|Kategori seçilmedi
Категория выбрана|Category selected|Kateqoriya seçilib|Kategori seçildi
Без категории|Uncategorized|Kateqoriyasız|Kategorisiz
Несовпадение названий файлов|File name mismatch|Fayl adları uyğun deyil|Dosya adları uyuşmuyor
Несовпадение расширений|Extension mismatch|Fayl uzantıları uyğun deyil|Dosya uzantıları uyuşmuyor
Проблемы с PDF|PDF issues|PDF problemləri|PDF sorunları
Проблемы с DOC / DOCX|DOC / DOCX issues|DOC / DOCX problemləri|DOC / DOCX sorunları
Проблемы с EPUB|EPUB issues|EPUB problemləri|EPUB sorunları
Обложка отсутствует в EPUB|Missing EPUB cover|EPUB üz qabığı yoxdur|EPUB kapağı eksik
Отсутствуют файлы|Missing files|Fayllar çatışmır|Eksik dosyalar
Пустые файлы|Empty files|Boş fayllar|Boş dosyalar
Лишние и повторяющиеся файлы|Extra and duplicate files|Artıq və təkrarlanan fayllar|Fazla ve yinelenen dosyalar
Другие замечания|Other warnings|Digər qeydlər|Diğer uyarılar
По категории|By category|Kateqoriyaya görə|Kategoriye göre
Исправить все|Fix all|Hamısını düzəlt|Tümünü düzelt
Исправить|Fix|Düzəlt|Düzelt
Исправить названия файлов?|Fix file names?|Fayl adları düzəldilsin?|Dosya adları düzeltilecek mi?
Исправлено|Fixed|Düzəldildi|Düzeltildi
Пропущено|Skipped|Ötürüldü|Atlandı
Конфликты пропущены|Conflicts skipped|Ziddiyyətlər ötürüldü|Çakışmalar atlandı
Файлы будут переименованы без преобразования содержимого.|Files will be renamed without converting their content.|Faylların məzmunu dəyişdirilmədən adları dəyişdiriləcək.|Dosyalar içerikleri dönüştürülmeden yeniden adlandırılacak.
Изменить сведения|Edit details|Məlumatları dəyiş|Bilgileri düzenle
Сведения сохранены|Details saved|Məlumatlar saxlanıldı|Bilgiler kaydedildi
Обложка встроена|Cover embedded|Üz qabığı əlavə edilib|Kapak gömülü
Обложка отсутствует|Cover missing|Üz qabığı yoxdur|Kapak eksik
Обложка EPUB не подтверждена|EPUB cover not verified|EPUB üz qabığı təsdiqlənməyib|EPUB kapağı doğrulanmadı
Вставить JPG|Embed JPG|JPG əlavə et|JPG göm
Не удалось прочитать структуру EPUB|Could not read EPUB structure|EPUB strukturu oxunmadı|EPUB yapısı okunamadı
Не удалось прочитать структуру файла|Could not read file structure|Fayl strukturu oxunmadı|Dosya yapısı okunamadı
Не найдена структура Word|Word structure not found|Word strukturu tapılmadı|Word yapısı bulunamadı
Не распознана структура Word|Unrecognized Word structure|Word strukturu tanınmadı|Word yapısı tanınmadı
Не распознан формат Word|Unrecognized Word format|Word formatı tanınmadı|Word biçimi tanınmadı
Не найден основной XML документа Word|Main Word document XML missing|Word sənədinin əsas XML faylı tapılmadı|Word belgesinin ana XML dosyası bulunamadı
Неверная структура DOC|Invalid DOC structure|DOC strukturu yanlışdır|Geçersiz DOC yapısı
Слишком большая структура DOC|DOC structure too large|DOC strukturu çox böyükdür|DOC yapısı çok büyük
Документ защищён паролем|Password-protected document|Sənəd parolla qorunur|Parola korumalı belge
Несовпадение расширения: настоящий формат DOC|Extension mismatch: actual format DOC|Uzantı uyğun deyil: həqiqi format DOC|Uzantı uyuşmuyor: gerçek biçim DOC
Несовпадение расширения: настоящий формат DOCX|Extension mismatch: actual format DOCX|Uzantı uyğun deyil: həqiqi format DOCX|Uzantı uyuşmuyor: gerçek biçim DOCX
Несовпадение расширения: настоящий формат RTF|Extension mismatch: actual format RTF|Uzantı uyğun deyil: həqiqi format RTF|Uzantı uyuşmuyor: gerçek biçim RTF
Документ Word в формате HTML|Word document in HTML format|HTML formatlı Word sənədi|HTML biçiminde Word belgesi
Документ Word в формате ODT|Word document in ODT format|ODT formatlı Word sənədi|ODT biçiminde Word belgesi
Игнорировать предупреждение|Ignore warning|Xəbərdarlığa məhəl qoyma|Uyarıyı yok say
Игнорировать предупреждение?|Ignore warning?|Xəbərdarlıq nəzərə alınmasın?|Uyarı yok sayılsın mı?
Игнорировать|Ignore|Məhəl qoyma|Yok say
Предупреждение скрыто|Warning hidden|Xəbərdarlıq gizlədildi|Uyarı gizlendi
Только для текущей версии файла. После изменения проверка будет выполнена повторно.|Only for this file revision. It will be checked again after modification.|Yalnız faylın cari versiyası üçün. Dəyişdikdə yenidən yoxlanılacaq.|Yalnızca bu dosya sürümü için. Değiştiğinde yeniden denetlenir.
Это замечание нельзя игнорировать.|This warning cannot be ignored.|Bu qeydi gizlətmək olmaz.|Bu uyarı yok sayılamaz.
Файл будет перемещён в папку книги и переименован.|The file will be moved into the book folder and renamed.|Fayl kitab qovluğuna köçürüləcək və adı dəyişdiriləcək.|Dosya kitap klasörüne taşınacak ve yeniden adlandırılacak.
Старая версия будет сохранена в скрытой резервной копии.|The old version will be kept as a hidden backup.|Köhnə versiya gizli ehtiyat nüsxədə saxlanılacaq.|Eski sürüm gizli bir yedek olarak saklanacak.
Исходный файл исчезнет из прежней папки.|The source file will leave its previous folder.|İlkin fayl əvvəlki qovluqdan çıxarılacaq.|Kaynak dosya önceki klasöründen kaldırılacak.
Выберите исходный файл вне библиотеки.|Choose a source file outside the library.|Kitabxanadan kənarda ilkin fayl seçin.|Kitaplık dışında kaynak dosya seçin.
Выбрать файлы…|Choose files…|Faylları seç…|Dosyaları seç…
Выберите файлы книги|Choose book files|Kitab fayllarını seçin|Kitap dosyalarını seçin
Добавить ещё книгу|Add another book|Başqa kitab əlavə et|Başka kitap ekle
Добавить книги?|Add books?|Kitablar əlavə edilsin?|Kitaplar eklensin mi?
Выбранные файлы будут перемещены в библиотеку и переименованы.|Selected files will be moved into the library and renamed.|Seçilmiş fayllar kitabxanaya köçürüləcək və adları dəyişdiriləcək.|Seçilen dosyalar kitaplığa taşınacak ve yeniden adlandırılacak.
В очереди|Queued|Növbədə|Sırada
Некоторые книги не добавлены|Some books could not be added|Bəzi kitablar əlavə edilmədi|Bazı kitaplar eklenemedi
Книги добавлены|Books added|Kitablar əlavə edildi|Kitaplar eklendi
Слишком много файлов.|Too many files.|Həddindən artıq fayl var.|Çok fazla dosya var.
Некорректный выбор.|Invalid selection.|Yanlış seçim.|Geçersiz seçim.
Исходный файл изменился при переносе.|Source file changed during transfer.|Köçürmə zamanı ilkin fayl dəyişdi.|Taşıma sırasında kaynak dosya değişti.
Экспорт книг в ZIP|Export books to ZIP|Kitabları ZIP-ə ixrac et|Kitapları ZIP olarak dışa aktar
Что экспортировать|What to export|Nə ixrac edilsin|Dışa aktarılacaklar
Вся библиотека|Entire library|Bütün kitabxana|Tüm kitaplık
Языки|Languages|Dillər|Diller
Категории|Categories|Kateqoriyalar|Kategoriler
Отдельные книги|Individual books|Ayrı-ayrı kitablar|Tek tek kitaplar
Текущие результаты поиска|Current search results|Cari axtarış nəticələri|Geçerli arama sonuçları
Выберите один или несколько вариантов|Select one or more options|Bir və ya bir neçə variant seçin|Bir veya daha fazla seçenek seçin
Все файлы, включая KC и OPF|All files, including KC and OPF|KC və OPF daxil bütün fayllar|KC ve OPF dahil tüm dosyalar
Структура папок будет сохранена. Исходные файлы не изменятся.|Folder structure will be preserved. Source files will not change.|Qovluq strukturu saxlanılacaq. İlkin fayllar dəyişməyəcək.|Klasör yapısı korunur. Kaynak dosyalar değişmez.
Выберите книги для экспорта.|Choose books to export.|İxrac üçün kitabları seçin.|Dışa aktarılacak kitapları seçin.
Не найдено файлов для экспорта|No files to export|İxrac üçün fayl tapılmadı|Dışa aktarılacak dosya bulunamadı
Размер до сжатия.|Size before compression.|Sıxılmadan əvvəl ölçü.|Sıkıştırma öncesi boyut.
Экспортировать|Export|İxrac et|Dışa aktar
Создание ZIP…|Creating ZIP…|ZIP yaradılır…|ZIP oluşturuluyor…
Архив ZIP сохранён|ZIP archive saved|ZIP arxivi saxlanıldı|ZIP arşivi kaydedildi
Выберите ZIP-файл.|Choose a ZIP file.|ZIP faylı seçin.|ZIP dosyası seçin.
Выберите место вне библиотеки.|Choose a location outside the library.|Kitabxanadan kənarda yer seçin.|Kitaplık dışında bir konum seçin.
Книг|Books|Kitablar|Kitaplar
Файлов|Files|Fayllar|Dosyalar
Форматы|Formats|Formatlar|Biçimler
Действия с книгами|Book actions|Kitab əməliyyatları|Kitap işlemleri
История изменений|Change history|Dəyişiklik tarixçəsi|Değişiklik geçmişi
Статистика файлов|File statistics|Fayl statistikası|Dosya istatistikleri
Действия|Actions|Əməliyyatlar|İşlemler
Не опубликованные|Unpublished|Dərc edilməyənlər|Yayımlanmayanlar
Ошибки публикации|Publication errors|Dərc xətaları|Yayınlama hataları
Ошибка публикации|Publication error|Dərc xətası|Yayınlama hatası
Остановить после текущей книги|Stop after current book|Cari kitabdan sonra dayandır|Geçerli kitaptan sonra durdur
Выполнено|Completed|Tamamlandı|Tamamlandı
Операция остановлена.|Operation stopped.|Əməliyyat dayandırıldı.|İşlem durduruldu.
Выберите один или несколько файлов.|Select one or more files.|Bir və ya bir neçə fayl seçin.|Bir veya daha fazla dosya seçin.
Без файлов|Without files|Faylsız|Dosyasız
Проверка новых книг|Review new books|Yeni kitabları yoxlayın|Yeni kitapları gözden geçir
Проверьте название, автора, язык и категорию. Файлы ещё не перемещены.|Review title, author, language and category. Files have not been moved yet.|Adı, müəllifi, dili və kateqoriyanı yoxlayın. Fayllar hələ köçürülməyib.|Başlık, yazar, dil ve kategoriyi kontrol edin. Dosyalar henüz taşınmadı.
Проверьте повторяющиеся названия книг.|Check duplicate book names.|Təkrarlanan kitab adlarını yoxlayın.|Tekrarlanan kitap adlarını kontrol edin.
Добавление книг|Adding books|Kitabların əlavə edilməsi|Kitap ekleme
Изменить категорию|Change category|Kateqoriyanı dəyiş|Kategori değiştir
Преобразовать в DOCX|Convert to DOCX|DOCX formatına çevir|DOCX biçimine dönüştür
Преобразовать в DOCX?|Convert to DOCX?|DOCX formatına çevirilsin?|DOCX biçimine dönüştürülsün mü?
Вставить JPG в EPUB|Embed JPG in EPUB|JPG-ni EPUB-a əlavə et|JPG dosyasını EPUB içine ekle
Исправить названия файлов|Correct file names|Fayl adlarını düzəlt|Dosya adlarını düzelt
Переместить в корзину|Move to Trash|Səbətə köçür|Çöp Sepetine taşı
Опубликовать на сайте|Publish to website|Saytda dərc et|Sitede yayımla
Выбрано|Selected|Seçilib|Seçildi
Папки книг будут перемещены в системную корзину.|Book folders will be moved to the system Trash.|Kitab qovluqları sistem səbətinə köçürüləcək.|Kitap klasörleri sistem Çöp Sepetine taşınacak.
Word или LibreOffice преобразует документ. Исходник сохраняется в скрытой резервной копии. Проверьте оформление.|Word or LibreOffice will convert the document. The original is kept in a hidden backup. Check the formatting.|Word və ya LibreOffice sənədi çevirəcək. Orijinal gizli ehtiyat nüsxədə saxlanılır. Tərtibatı yoxlayın.|Word veya LibreOffice belgeyi dönüştürür. Orijinal gizli yedekte saklanır. Biçimlendirmeyi kontrol edin.
EPUB будет изменён. Сохраните резервную копию важных файлов.|The EPUB will be modified. Back up important files.|EPUB dəyişdiriləcək. Vacib faylların ehtiyat nüsxəsini saxlayın.|EPUB değiştirilecek. Önemli dosyaları yedekleyin.
Папки выбранных книг будут перемещены. При совпадении названий операция пропускается.|Selected book folders will be moved. Name conflicts are skipped.|Seçilmiş kitab qovluqları köçürüləcək. Ad uyğun gəldikdə əməliyyat buraxılır.|Seçilen kitap klasörleri taşınacak. Ad çakışmaları atlanır.
Отменить последнее переименование|Undo last rename|Son ad dəyişməsini geri al|Son yeniden adlandırmayı geri al
Отменить последнее переименование?|Undo last rename?|Son ad dəyişməsi geri alınsın?|Son yeniden adlandırma geri alınsın mı?
Отменено|Undone|Geri alındı|Geri alındı
Отмена возможна, если папка не изменилась.|Undo is available if the folder has not changed.|Qovluq dəyişməyibsə geri alma mümkündür.|Klasör değişmediyse geri alınabilir.
Изменение отменено|Change undone|Dəyişiklik geri alındı|Değişiklik geri alındı
Публикация через API сайта (бета)|Website API publishing (beta)|Sayt API ilə dərc (beta)|Site API ile yayınlama (beta)
Адрес сайта|Website address|Sayt ünvanı|Site adresi
Войдите в отдельном окне администратора, затем закройте его и нажмите «Синхронизировать». Сессия хранится только до выхода из программы.|Sign in in the separate admin window, close it and choose Synchronize. The session lasts until the app exits.|Ayrı admin pəncərəsində daxil olun, sonra bağlayın və sinxronlaşdırın. Sessiya proqram bağlanana qədər saxlanılır.|Ayrı yönetici penceresinde oturum açın, kapatın ve eşitleyin. Oturum uygulama kapanana kadar saklanır.
Настроить Supabase (только чтение)|Configure Supabase (read only)|Supabase-i qur (yalnız oxu)|Supabase ayarları (salt okunur)
Войти на сайт|Sign in to website|Sayta daxil ol|Siteye giriş yap
Вход на сайт|Website sign-in|Sayta giriş|Siteye giriş
Сначала сохраните описание.|Save the description first.|Əvvəlcə təsviri saxlayın.|Önce açıklamayı kaydedin.
Проверка данных сайта…|Checking website data…|Sayt məlumatları yoxlanılır…|Site verileri kontrol ediliyor…
Выберите|Select|Seçin|Seçin
Авторы на сайте|Website authors|Saytdakı müəlliflər|Sitedeki yazarlar
Категория на сайте|Website category|Saytdakı kateqoriya|Sitedeki kategori
Количество страниц|Page count|Səhifə sayı|Sayfa sayısı
PNG, PDF, DOCX и EPUB будут отправлены на сайт. Запись может появиться до завершения загрузки. При сбое проверьте админ-панель.|PNG, PDF, DOCX and EPUB will be uploaded. The entry may appear before uploads finish. If an error occurs, check the admin panel.|PNG, PDF, DOCX və EPUB sayta göndəriləcək. Qeyd yükləmə tamamlanmadan görünə bilər. Xəta olarsa admin panelini yoxlayın.|PNG, PDF, DOCX ve EPUB yüklenecek. Kayıt yükleme bitmeden görünebilir. Hata olursa yönetim panelini kontrol edin.
Продолжение незавершённой публикации.|Resume incomplete publishing.|Yarımçıq dərcin davamı.|Tamamlanmamış yayına devam.
Опубликовать|Publish|Dərc et|Yayımla
Выберите автора, категорию и количество страниц.|Select author, category and page count.|Müəllif, kateqoriya və səhifə sayını seçin.|Yazar, kategori ve sayfa sayısını seçin.
Загрузка файлов… Не закрывайте программу.|Uploading files… Leave the app open.|Fayllar yüklənir… Proqramı bağlamayın.|Dosyalar yükleniyor… Uygulamayı kapatmayın.
Файлы отправлены на сайт|Files uploaded to website|Fayllar sayta göndərildi|Dosyalar siteye yüklendi
Следующая книга?|Next book?|Növbəti kitab?|Sonraki kitap?
Документ обработан|Document processed|Sənəd işləndi|Belge işlendi
Нет изменений для отмены.|No changes to undo.|Geri alınacaq dəyişiklik yoxdur.|Geri alınacak değişiklik yok.
Папка изменилась. Безопасная отмена невозможна.|The folder has changed. Safe undo is unavailable.|Qovluq dəyişib. Təhlükəsiz geri alma mümkün deyil.|Klasör değişti. Güvenli geri alma mümkün değil.
Установите Microsoft Word или LibreOffice.|Install Microsoft Word or LibreOffice.|Microsoft Word və ya LibreOffice quraşdırın.|Microsoft Word veya LibreOffice yükleyin.
Конвертация не удалась. Исходный файл сохранён.|Conversion failed. The original file is preserved.|Çevirmə alınmadı. Orijinal fayl saxlanıldı.|Dönüştürme başarısız. Orijinal dosya korundu.
Укажите HTTPS-адрес сайта без пути.|Enter an HTTPS website address without a path.|Yolsuz HTTPS sayt ünvanı daxil edin.|Yol içermeyen HTTPS site adresi girin.
Войдите в админ-панель сайта.|Sign in to the website admin panel.|Saytın admin panelinə daxil olun.|Site yönetim paneline giriş yapın.
Некорректный адрес API.|Invalid API address.|Yanlış API ünvanı.|Geçersiz API adresi.
Проверьте вход и права.|Check sign-in and permissions.|Giriş və icazələri yoxlayın.|Oturumu ve izinleri kontrol edin.
Не удалось получить ответ API сайта. Проверьте подключение.|Website API did not respond. Check connection.|Sayt API cavab vermədi. Bağlantını yoxlayın.|Site API yanıt vermedi. Bağlantıyı kontrol edin.
Неожиданный адрес загрузки файла.|Unexpected file upload address.|Gözlənilməz fayl yükləmə ünvanı.|Beklenmeyen dosya yükleme adresi.
Загрузка файла не удалась.|File upload failed.|Fayl yüklənmədi.|Dosya yüklenemedi.
Неизвестная структура каталога сайта.|Unrecognized website catalog structure.|Sayt kataloqunun strukturu tanınmadı.|Site katalog yapısı tanınmadı.
Неизвестное количество книг на сайте.|Unknown website book count.|Saytdakı kitab sayı məlum deyil.|Sitedeki kitap sayısı bilinmiyor.
Каталог изменился. Повторите синхронизацию.|Catalog changed. Synchronize again.|Kataloq dəyişdi. Yenidən sinxronlaşdırın.|Katalog değişti. Yeniden eşitleyin.
Не удалось загрузить полный каталог сайта.|Could not retrieve the complete website catalog.|Tam sayt kataloqu yüklənmədi.|Site kataloğunun tamamı alınamadı.
Сайт поддерживает четыре языка: az, en, ru, tr.|The website supports four languages: az, en, ru, tr.|Sayt dörd dili dəstəkləyir: az, en, ru, tr.|Site dört dili destekler: az, en, ru, tr.
Заполните описание и категорию книги.|Provide the book description and category.|Kitabın təsvirini və kateqoriyasını doldurun.|Kitap açıklamasını ve kategorisini doldurun.
Для публикации нужны все шесть файлов без дубликатов.|All six files are required with no duplicates.|Dərc üçün təkrarsız altı fayl tələb olunur.|Yayın için altı dosyanın tümü gerekir, tekrar olmamalıdır.
Исправьте формат и замечания перед публикацией|Correct format and warnings before publishing|Dərcdən əvvəl formatı və qeydləri düzəldin|Yayın öncesi biçimi ve uyarıları düzeltin
Неизвестен результат создания книги. Проверьте админ-панель; повторная публикация заблокирована.|Book creation outcome is unknown. Check the admin panel; repeat publishing is blocked.|Kitabın yaradılması nəticəsi məlum deyil. Admin panelini yoxlayın; təkrar dərc bloklanıb.|Kitap oluşturma sonucu bilinmiyor. Yönetim panelini kontrol edin; tekrar yayın engellendi.
На сайте уже есть книга с таким названием. Проверьте совпадение.|A book with this title already exists on the website. Check the match.|Saytda bu adda kitab var. Uyğunluğu yoxlayın.|Sitede bu başlıkta kitap zaten var. Eşleşmeyi kontrol edin.
Книга уже опубликована.|Book already published.|Kitab artıq dərc olunub.|Kitap zaten yayımlandı.
Созданная запись не найдена. Проверьте админ-панель.|Created entry not found. Check the admin panel.|Yaradılmış qeyd tapılmadı. Admin panelini yoxlayın.|Oluşturulan kayıt bulunamadı. Yönetim panelini kontrol edin.
Укажите количество страниц.|Enter page count.|Səhifə sayını daxil edin.|Sayfa sayısını girin.
Выберите авторов на сайте.|Select website authors.|Saytdakı müəllifləri seçin.|Sitedeki yazarları seçin.
Выберите автора и категорию на сайте.|Select website author and category.|Saytdakı müəllifi və kateqoriyanı seçin.|Sitedeki yazar ve kategoriyi seçin.
Проверьте админ-панель; повторная публикация заблокирована.|Check the admin panel; repeat publishing is blocked.|Admin panelini yoxlayın; təkrar dərc bloklanıb.|Yönetim panelini kontrol edin; tekrar yayın engellendi.
Книга изменилась после начала публикации. Проверьте админ-панель.|Book changed after publishing began. Check the admin panel.|Dərc başlayandan sonra kitab dəyişib. Admin panelini yoxlayın.|Yayın başladıktan sonra kitap değişti. Yönetim panelini kontrol edin.
Файл изменился при публикации.|File changed during publishing.|Dərc zamanı fayl dəyişdi.|Yayın sırasında dosya değişti.
Неизвестная структура ответа загрузки.|Unrecognized upload response structure.|Yükləmə cavabının strukturu tanınmadı.|Yükleme yanıt yapısı tanınmadı.
Загрузка завершена, но сайт не подтвердил все форматы. Проверьте админ-панель.|Upload finished but website did not confirm all formats. Check the admin panel.|Yükləmə bitdi, lakin sayt bütün formatları təsdiqləmədi. Admin panelini yoxlayın.|Yükleme bitti fakat site tüm biçimleri doğrulamadı. Yönetim panelini kontrol edin.
Загружено книг:|Books loaded:|Yüklənmiş kitablar:|Yüklenen kitaplar:
Синхронизация|Synchronization|Sinxronizasiya|Eşitleme
Загрузка каталога сайта…|Loading website catalog…|Sayt kataloqu yüklənir…|Site kataloğu yükleniyor…
Предыдущий каталог сохранится, если загрузка прервётся.|The previous catalog is retained if loading fails.|Yükləmə dayansa, əvvəlki kataloq saxlanacaq.|Yükleme kesilirse önceki katalog korunur.
Выбрать существующего автора|Choose existing author|Mövcud müəllifi seçin|Mevcut yazarı seçin
Похожие и существующие авторы|Similar and existing authors|Oxşar və mövcud müəlliflər|Benzer ve mevcut yazarlar
Нет книг в каталоге|No books in the catalog|Kataloqda kitab yoxdur|Katalogda kitap yok
По количеству книг|By number of books|Kitab sayına görə|Kitap sayısına göre
По имени|By name|Ada görə|Ada göre
Только возможные совпадения|Possible matches only|Yalnız mümkün uyğunluqlar|Yalnız olası eşleşmeler
Отметьте варианты имени одного автора, затем нажмите «Объединить».|Select name variants for the same author and click Merge.|Eyni müəllifin ad variantlarını seçin və Birləşdir düyməsini basın.|Aynı yazarın ad seçeneklerini işaretleyip Birleştir düğmesine basın.
Объединить|Merge|Birləşdir|Birleştir
Показать книги|Show books|Kitabları göstər|Kitapları göster
Похожие имена|Similar names|Oxşar adlar|Benzer adlar
Выберите правильное имя|Choose the correct name|Düzgün adı seçin|Doğru adı seçin
Основное имя|Canonical name|Əsas ad|Ana ad
Другое имя…|Other name…|Başqa ad…|Başka ad…
Будут переименованы папки и файлы выбранных авторов. Сайт, OPF и KC не меняются.|Folders and files of the selected authors will be renamed. Website, OPF and KC remain unchanged.|Seçilmiş müəlliflərin qovluq və fayl adları dəyişəcək. Sayt, OPF və KC dəyişməyəcək.|Seçilen yazarların klasör ve dosyaları yeniden adlandırılacak. Site, OPF ve KC değişmez.
Укажите имя автора|Enter author name|Müəllifin adını daxil edin|Yazar adını girin
Проверка переименования|Rename preview|Ad dəyişikliklərinə baxış|Yeniden adlandırma önizlemesi
Сначала устраните конфликты названий.|Resolve name conflicts first.|Əvvəlcə ad ziddiyyətlərini aradan qaldırın.|Önce ad çakışmalarını giderin.
Переименование книг…|Renaming books…|Kitab adları dəyişdirilir…|Kitaplar yeniden adlandırılıyor…
Исправлено книг:|Books corrected:|Düzəldilmiş kitablar:|Düzeltilen kitaplar:
Если автора нет, добавьте его в админ-панели сайта.|If the author is missing, add them in the website admin panel.|Müəllif yoxdursa, saytın admin panelində əlavə edin.|Yazar yoksa site yönetim panelinde ekleyin.
Объединение авторов|Merge authors|Müəlliflərin birləşdirilməsi|Yazarları birleştir
Выберите авторов для объединения.|Select authors to merge.|Birləşdiriləcək müəllifləri seçin.|Birleştirilecek yazarları seçin.
Имя автора не должно содержать разделитель « - ».|Author name must not contain the separator « - ».|Müəllif adında « - » ayırıcısı olmamalıdır.|Yazar adı « - » ayırıcısını içermemelidir.
Закройте документ Word перед переименованием.|Close the Word document before renaming.|Adı dəyişməzdən əvvəl Word sənədini bağlayın.|Yeniden adlandırmadan önce Word belgesini kapatın.
Несколько книг получат одинаковое название.|Multiple books would have the same name.|Bir neçə kitab eyni adı alacaq.|Birden çok kitap aynı adı alacak.
Несколько файлов получат одинаковое название.|Multiple files would have the same name.|Bir neçə fayl eyni adı alacaq.|Birden çok dosya aynı adı alacak.
Список авторов изменился. Обновите каталог.|The author list changed. Refresh the catalog.|Müəllif siyahısı dəyişdi. Kataloqu yeniləyin.|Yazar listesi değişti. Kataloğu yenileyin.
Переименование не завершено:|Rename did not finish:|Ad dəyişdirilməsi tamamlanmadı:|Yeniden adlandırma tamamlanmadı:
Автоисправление|Automatic fixes|Avtomatik düzəliş|Otomatik düzeltme
Создать PDF из Word|Create PDF from Word|Word sənədindən PDF yarat|Word belgesinden PDF oluştur
Создать недостающие PDF|Create missing PDFs|Çatışmayan PDF fayllarını yarat|Eksik PDF dosyalarını oluştur
Создать PDF|Create PDF|PDF yarat|PDF oluştur
Создание PDF|Creating PDF|PDF yaradılır|PDF oluşturma
PDF создан. Проверьте оформление.|PDF created. Check the formatting.|PDF yaradıldı. Tərtibatı yoxlayın.|PDF oluşturuldu. Biçimlendirmeyi kontrol edin.
PDF уже существует. Он не будет заменён.|PDF already exists. It will not be replaced.|PDF artıq mövcuddur. Əvəz edilməyəcək.|PDF zaten var. Değiştirilmeyecek.
Нужен один исходный DOC или DOCX.|Exactly one source DOC or DOCX is required.|Bir mənbə DOC və ya DOCX faylı lazımdır.|Tek bir kaynak DOC veya DOCX gerekli.
Закройте документ Word перед преобразованием.|Close the Word document before conversion.|Çevirmədən əvvəl Word sənədini bağlayın.|Dönüştürmeden önce Word belgesini kapatın.
Проверьте документ Word вручную.|Check the Word document manually.|Word sənədini əl ilə yoxlayın.|Word belgesini elle kontrol edin.
Документ содержит внешние ссылки на файлы. Сохраните PDF в Word вручную.|The document contains external file links. Save the PDF in Word manually.|Sənəddə xarici fayl keçidləri var. PDF-i Word-də əl ilə saxlayın.|Belge dış dosya bağlantıları içeriyor. PDF dosyasını Word içinde elle kaydedin.
Не удалось проверить созданный PDF.|Could not validate the created PDF.|Yaradılmış PDF yoxlanıla bilmədi.|Oluşturulan PDF doğrulanamadı.
Не удалось создать PDF. Проверьте Word и разрешение автоматизации macOS. Исходник сохранён.|Could not create PDF. Check Word and macOS automation permission. The original is preserved.|PDF yaradıla bilmədi. Word proqramını və macOS avtomatlaşdırma icazəsini yoxlayın. Mənbə fayl saxlanılıb.|PDF oluşturulamadı. Word programını ve macOS otomasyon iznini kontrol edin. Kaynak dosya korundu.
Файл уже существует или изменился.|The file already exists or has changed.|Fayl artıq mövcuddur və ya dəyişib.|Dosya zaten var veya değişmiş.
Файлы изменились после проверки. Повторите проверку.|Files changed after the check. Run the check again.|Yoxlamadan sonra fayllar dəyişib. Yoxlamanı təkrarlayın.|Dosyalar kontrolden sonra değişti. Kontrolü tekrarlayın.
Обложку нужно проверить вручную.|The cover needs manual review.|Üz qabığını əl ilə yoxlamaq lazımdır.|Kapak elle kontrol edilmeli.
Нет книг с отсутствующим PDF и одним DOC / DOCX|No books with a missing PDF and exactly one DOC / DOCX|PDF olmayan və bir DOC / DOCX faylı olan kitab yoxdur|PDF eksik ve tek DOC / DOCX olan kitap yok
Книг для преобразования:|Books to convert:|Çevriləcək kitablar:|Dönüştürülecek kitaplar:
Microsoft Word (или LibreOffice, если Word не установлен). Исходники и существующие PDF не изменяются. Проверьте оформление созданных файлов.|Microsoft Word (or LibreOffice if Word is not installed). Originals and existing PDFs are unchanged. Check the formatting of the created files.|Microsoft Word (Word quraşdırılmayıbsa, LibreOffice). Mənbə və mövcud PDF faylları dəyişmir. Yaradılan faylların tərtibatını yoxlayın.|Microsoft Word (Word kurulu değilse LibreOffice). Kaynak ve mevcut PDF dosyaları değişmez. Oluşturulan dosyaların biçimlendirmesini kontrol edin.
Поиск безопасных исправлений…|Finding safe fixes…|Təhlükəsiz düzəlişlər axtarılır…|Güvenli düzeltmeler aranıyor…
Остановить|Stop|Dayandır|Durdur
Проверено книг:|Books checked:|Yoxlanılan kitablar:|Kontrol edilen kitaplar:
Нет безопасных автоматических исправлений|No safe automatic fixes available|Təhlükəsiz avtomatik düzəliş yoxdur|Güvenli otomatik düzeltme yok
Названия файлов:|File names:|Fayl adları:|Dosya adları:
Расширения Word:|Word extensions:|Word uzantıları:|Word uzantıları:
Обложки EPUB:|EPUB covers:|EPUB üz qabıqları:|EPUB kapakları:
Исправляются только однозначные случаи. Для EPUB сохраняется резервная копия. Остальные замечания остаются для ручной проверки.|Only unambiguous issues are fixed. EPUB files are backed up. Other warnings remain for manual review.|Yalnız birmənalı hallar düzəldilir. EPUB üçün ehtiyat nüsxə saxlanılır. Digər qeydlər əl ilə yoxlanılmalıdır.|Yalnızca kesin durumlar düzeltilir. EPUB yedeklenir. Diğer uyarılar elle kontrol için kalır.
Обработка книг:|Processing books:|Kitablar emal olunur:|Kitaplar işleniyor:
Исправлено замечаний:|Warnings fixed:|Düzəldilən qeydlər:|Düzeltilen uyarılar:
Обработано книг:|Books processed:|Emal edilən kitablar:|İşlenen kitaplar:
Без автоматических исправлений:|Without automatic fixes:|Avtomatik düzəlişsiz:|Otomatik düzeltme olmayanlar:
Не удалось исправить:|Could not fix:|Düzəldilə bilmədi:|Düzeltilemedi:
Оставшиеся замечания доступны в разделе «Требуют проверки».|Remaining warnings are listed under Needs review.|Qalan qeydlər Yoxlama tələb edənlər bölməsindədir.|Kalan uyarılar Kontrol gerekli bölümündedir.
Откройте Microsoft Word один раз и повторите создание PDF. Не найдена временная папка Word.|Open Microsoft Word once and retry PDF creation. The Word temporary folder was not found.|Microsoft Word proqramını bir dəfə açın və PDF yaratmağı təkrarlayın. Word-ün müvəqqəti qovluğu tapılmadı.|Microsoft Word programını bir kez açın ve PDF oluşturmayı tekrar deneyin. Word geçici klasörü bulunamadı.
Временная папка Word недоступна. Исходник сохранён.|The Word temporary folder is inaccessible. The original is preserved.|Word-ün müvəqqəti qovluğu əlçatan deyil. Mənbə fayl saxlanılıb.|Word geçici klasörüne erişilemiyor. Kaynak dosya korundu.
Последние готовые|Recently completed|Son hazır kitablar|Son hazırlanan kitaplar
К публикации|Ready to publish|Dərc edilməyə hazır|Yayımlanmaya hazır
Опубликованы вручную|Manually published|Əl ilə dərc edilənlər|Elle yayımlananlar
Опубликовано вручную|Manually published|Əl ilə dərc edilib|Elle yayımlandı
Приблизительная дата по файлам|Approximate date from files|Fayllara əsasən təxmini tarix|Dosyalara göre yaklaşık tarih
Дата обнаружения готовности|Date marked ready|Hazır olma tarixi|Hazır olma tarihi
Заменить обложку EPUB?|Replace the EPUB cover?|EPUB üz qabığı dəyişdirilsin?|EPUB kapağı değiştirilsin mi?
Заменить обложку EPUB|Replace EPUB cover|EPUB üz qabığını dəyiş|EPUB kapağını değiştir
Обложка EPUB заменена|EPUB cover replaced|EPUB üz qabığı dəyişdirildi|EPUB kapağı değiştirildi
Вставить / заменить обложку EPUB|Insert / replace EPUB cover|EPUB üz qabığını əlavə et / dəyiş|EPUB kapağını ekle / değiştir
Будет использована текущая JPG-обложка из папки книги. Исходный EPUB сохраняется в скрытой резервной копии.|The current JPG in the book folder will be used. The original EPUB is kept as a hidden backup.|Kitab qovluğundakı cari JPG üz qabığı istifadə olunacaq. Orijinal EPUB gizli ehtiyat nüsxədə saxlanılacaq.|Kitap klasöründeki mevcut JPG kapak kullanılacak. Orijinal EPUB gizli yedek olarak saklanacak.
Отметить как опубликованные вручную|Mark as manually published|Əl ilə dərc edilmiş kimi qeyd et|Elle yayımlandı olarak işaretle
Снять отметку о публикации|Remove publication mark|Dərc qeydini sil|Yayın işaretini kaldır
Отметить ручную публикацию?|Mark manual publication?|Əl ilə dərc qeyd edilsin?|Elle yayın işaretlensin mi?
Снять отметку о публикации?|Remove publication mark?|Dərc qeydi silinsin?|Yayın işareti kaldırılsın mı?
Изменится только отметка в программе. Сайт не будет изменён.|Only the local mark changes. The website will not be changed.|Yalnız proqramdakı qeyd dəyişəcək. Sayt dəyişdirilməyəcək.|Yalnızca programdaki işaret değişir. Site değiştirilmeyecek.
Книга ещё не готова.|The book is not ready yet.|Kitab hələ hazır deyil.|Kitap henüz hazır değil.
Шаблон мокапа|Mockup template|Mokap şablonu|Maket şablonu
Выберите PSD-шаблон мокапа|Choose a PSD mockup template|PSD mokap şablonunu seçin|PSD maket şablonunu seçin
Создать мокап|Create mockup|Mokap yarat|Maket oluştur
Создание мокапа…|Creating mockup…|Mokap yaradılır…|Maket oluşturuluyor…
Создание мокапа|Creating mockup|Mokap yaradılır|Maket oluşturuluyor
Мокап создан|Mockup created|Mokap yaradıldı|Maket oluşturuldu
Создать недостающие мокапы|Create missing mockups|Çatışmayan mokapları yarat|Eksik maketleri oluştur
Создать мокапы|Create mockups|Mokapları yarat|Maketleri oluştur
Сначала выберите шаблон мокапа.|Choose a mockup template first.|Əvvəlcə mokap şablonunu seçin.|Önce maket şablonunu seçin.
Шаблон мокапа сохранён|Mockup template saved|Mokap şablonu saxlanıldı|Maket şablonu kaydedildi
Выберите один раз совместимый PSD с отдельными слоями фона, тени, обложки и бликов.|Select a compatible PSD with separate background, shadow, cover and highlight layers once.|Fon, kölgə, üz qabığı və işıq qatları ayrı olan uyğun PSD faylını bir dəfə seçin.|Arka plan, gölge, kapak ve parlama katmanları ayrı olan uyumlu PSD dosyasını bir kez seçin.
Обложка будет растянута до границ шаблона.|The cover will stretch to fit the template.|Üz qabığı şablonun sərhədlərinə qədər uzadılacaq.|Kapak şablonun sınırlarına kadar uzatılacak.
Выбрать шаблон|Choose template|Şablon seç|Şablon seç
Заменить шаблон|Replace template|Şablonu dəyiş|Şablonu değiştir
Шаблон не выбран|No template selected|Şablon seçilməyib|Şablon seçilmedi
Исходные JPG и существующие PNG не изменяются.|Original JPG and existing PNG files are not changed.|Orijinal JPG və mövcud PNG faylları dəyişdirilmir.|Orijinal JPG ve mevcut PNG dosyaları değiştirilmez.
Шаблон PSD не поддерживается. Нужны слои Background, Shadows, Cover и Highlights.|Unsupported PSD template. Background, Shadows, Cover and Highlights layers are required.|PSD şablonu dəstəklənmir. Background, Shadows, Cover və Highlights qatları lazımdır.|PSD şablonu desteklenmiyor. Background, Shadows, Cover ve Highlights katmanları gerekli.
Не удалось создать мокап. Исходная обложка сохранена.|Could not create mockup. The original cover is preserved.|Mokap yaradıla bilmədi. Orijinal üz qabığı saxlanılıb.|Maket oluşturulamadı. Orijinal kapak korundu.
Мокап уже существует или обложку нужно проверить.|Mockup already exists or the cover needs review.|Mokap artıq mövcuddur və ya üz qabığı yoxlanılmalıdır.|Maket zaten var veya kapak kontrol edilmeli.
Не удалось проверить созданный PNG.|Could not validate the created PNG.|Yaradılan PNG yoxlanıla bilmədi.|Oluşturulan PNG doğrulanamadı.
Изменить мокап|Edit mockup|Mokapı dəyiş|Maketi düzenle
Некорректные параметры мокапа.|Invalid mockup settings.|Mokap parametrləri yanlışdır.|Maket ayarları geçersiz.
Ширина|Width|En|Genişlik
Высота|Height|Hündürlük|Yükseklik
Сдвиг по горизонтали|Horizontal offset|Üfüqi sürüşdürmə|Yatay kaydırma
Сдвиг по вертикали|Vertical offset|Şaquli sürüşdürmə|Dikey kaydırma
Предпросмотр мокапа|Mockup preview|Mokap önizləməsi|Maket önizlemesi
Перетаскивайте обложку мышью для изменения положения.|Drag the cover to change its position.|Mövqeyi dəyişmək üçün üz qabığını siçanla sürüşdürün.|Konumu değiştirmek için kapağı fareyle sürükleyin.
Размещение|Placement|Yerləşdirmə|Yerleşim
Растянуть до границ|Stretch to edges|Sərhədlərə qədər uzat|Kenarlara kadar esnet
Вписать целиком|Fit entire cover|Üz qabığını tam yerləşdir|Kapağın tamamını sığdır
Восстановить автоматический размер|Reset to automatic size|Avtomatik ölçünü bərpa et|Otomatik boyutu geri yükle
Уменьшите обложку, если текст находится слишком близко к краю. При уменьшении могут появиться белые поля.|Reduce the cover size if text is too close to an edge. White margins may appear.|Mətn kənara çox yaxındırsa, üz qabığını kiçildin. Ağ boşluqlar yarana bilər.|Metin kenara çok yakınsa kapağı küçültün. Beyaz boşluklar oluşabilir.
Предыдущий PNG сохранится в скрытой резервной копии. JPG не изменится.|The previous PNG will be kept as a hidden backup. The JPG will not change.|Əvvəlki PNG gizli ehtiyat nüsxədə saxlanılacaq. JPG dəyişməyəcək.|Önceki PNG gizli yedek olarak korunacak. JPG değişmeyecek.
Повторить предпросмотр|Retry preview|Önizləməni təkrarla|Önizlemeyi yeniden dene
Сохранить мокап|Save mockup|Mokapı saxla|Maketi kaydet
Обновление предпросмотра…|Updating preview…|Önizləmə yenilənir…|Önizleme güncelleniyor…
Мокап изменён|Mockup updated|Mokap dəyişdirildi|Maket güncellendi
Проверка каталога на дубликаты…|Checking catalog for duplicates…|Kataloqda təkrarlar yoxlanılır…|Katalogda yinelenen kayıtlar denetleniyor…
Создание карточки книги…|Creating book record…|Kitab qeydi yaradılır…|Kitap kaydı oluşturuluyor…
Загрузка и подтверждение файлов…|Uploading and confirming files…|Fayllar yüklənir və təsdiqlənir…|Dosyalar yükleniyor ve onaylanıyor…
Проверка публикации на сайте…|Verifying website publication…|Saytda nəşr yoxlanılır…|Sitedeki yayın doğrulanıyor…
Подтверждение|Confirming|Təsdiqlənir|Onaylanıyor
Ожидание|Waiting|Gözləyir|Bekliyor
Не закрывайте программу до завершения публикации.|Keep the app open until publication finishes.|Dərc bitənədək proqramı bağlamayın.|Yayın tamamlanana kadar uygulamayı kapatmayın.
Публикация подтверждена. Обновление каталога…|Publication verified. Refreshing catalog…|Dərc təsdiqləndi. Kataloq yenilənir…|Yayın doğrulandı. Katalog güncelleniyor…
Загрузка|Uploading|Yüklənir|Yükleniyor
Готово|Done|Hazır|Tamamlandı
Выберите от 1 до 500 книг.|Select 1 to 500 books.|1–500 kitab seçin.|1–500 kitap seçin.
Проверьте повторяющиеся книги в очереди.|Check for duplicate books in the queue.|Növbədə təkrarlanan kitabları yoxlayın.|Kuyruktaki yinelenen kitapları kontrol edin.
В очереди уже есть книга с таким названием.|A book with this title is already in the queue.|Bu adda kitab artıq növbədədir.|Bu başlıkta bir kitap zaten kuyrukta.
Некорректная книга в очереди.|Invalid book in the queue.|Növbədə yanlış kitab.|Kuyrukta geçersiz kitap.
Не удалось открыть каталог для публикации.|Could not open the catalog for publication.|Nəşr üçün kataloq açıla bilmədi.|Yayın için katalog açılamadı.
Не удалось завершить публикацию книги. Проверьте админ-панель.|Could not finish publishing the book. Check the admin panel.|Kitabın nəşri tamamlana bilmədi. İdarəetmə panelini yoxlayın.|Kitabın yayını tamamlanamadı. Yönetim panelini kontrol edin.
Не удалось подготовить книгу.|Could not prepare the book.|Kitab hazırlana bilmədi.|Kitap hazırlanamadı.
Подготовка к публикации|Preparing publication|Nəşrə hazırlıq|Yayına hazırlık
Опубликовать выбранные|Publish selected|Seçilənləri dərc et|Seçilenleri yayınla
До трёх книг одновременно.|Up to three books at once.|Eyni anda üç kitabadək.|Aynı anda üç kitaba kadar.
PNG, PDF, DOCX и EPUB будут отправлены на сайт. До трёх книг одновременно. Запись может появиться до завершения загрузки. При сбое проверьте админ-панель.|PNG, PDF, DOCX and EPUB will be uploaded. Up to three books at once. Records may appear before uploads finish. If an error occurs, check the admin panel.|PNG, PDF, DOCX və EPUB sayta yüklənəcək. Eyni anda üç kitabadək. Yükləmə bitmədən qeyd görünə bilər. Xəta olarsa, idarəetmə panelini yoxlayın.|PNG, PDF, DOCX ve EPUB yüklenecek. Aynı anda üç kitaba kadar. Yükleme bitmeden kayıt görünebilir. Hata oluşursa yönetim panelini kontrol edin.
Включить в публикацию|Include in publication|Nəşrə daxil et|Yayına dahil et
Требуется выбор|Selection required|Seçim tələb olunur|Seçim gerekli
Автор не найден в списке сайта.|Author not found in the website list.|Müəllif sayt siyahısında tapılmadı.|Yazar site listesinde bulunamadı.
Добавить автора|Add author|Müəllif əlavə et|Yazar ekle
Обновить список авторов|Refresh authors|Müəllif siyahısını yenilə|Yazar listesini yenile
Добавьте автора в окне сайта, затем обновите список авторов.|Add the author in the website window, then refresh the author list.|Sayt pəncərəsində müəllifi əlavə edin, sonra müəllif siyahısını yeniləyin.|Site penceresinde yazarı ekleyin, ardından yazar listesini yenileyin.
В браузере|In browser|Brauzerdə|Tarayıcıda
Добавьте автора в браузере, затем обновите список авторов.|Add the author in your browser, then refresh the author list.|Müəllifi brauzerdə əlavə edin, sonra müəllif siyahısını yeniləyin.|Yazarı tarayıcıda ekleyin, ardından yazar listesini yenileyin.
Не удалось открыть сайт в браузере.|Could not open the website in the browser.|Saytı brauzerdə açmaq mümkün olmadı.|Site tarayıcıda açılamadı.
Сообщение сайта|Website message|Sayt mesajı|Site mesajı
Список авторов обновлён|Author list refreshed|Müəllif siyahısı yeniləndi|Yazar listesi yenilendi
Ошибка публикации|Publication error|Nəşr xətası|Yayın hatası
Сначала сопоставьте книгу с сайтом на том же языке.|First link the book to a website record in the same language.|Əvvəlcə kitabı saytda eyni dildə olan qeydlə əlaqələndirin.|Önce kitabı sitede aynı dildeki kayıtla eşleştirin.
Сайт не вернул полный список авторов. Измените сведения вручную.|The website did not return the full author list. Edit the details manually.|Sayt tam müəllif siyahısını qaytarmadı. Məlumatları əl ilə dəyişin.|Site yazarların tam listesini döndürmedi. Bilgileri elle düzenleyin.
Категория сайта не найдена в библиотеке. Выберите категорию вручную.|Website category not found in the library. Choose a category manually.|Sayt kateqoriyası kitabxanada tapılmadı. Kateqoriyanı əl ilə seçin.|Site kategorisi kütüphanede bulunamadı. Kategoriyi elle seçin.
Сначала устраните повторяющиеся файлы.|Resolve duplicate files first.|Əvvəlcə təkrarlanan faylları düzəldin.|Önce yinelenen dosyaları düzeltin.
Название сайта нельзя безопасно записать в имя папки. Измените сведения вручную.|The website title cannot safely be used as a folder name. Edit the details manually.|Saytdakı adı qovluq adına təhlükəsiz yazmaq olmur. Məlumatları əl ilə dəyişin.|Site başlığı güvenle klasör adına yazılamıyor. Bilgileri elle düzenleyin.
Сведения изменились. Повторите сверку.|Details changed. Review again.|Məlumatlar dəyişib. Yenidən yoxlayın.|Bilgiler değişti. Tekrar karşılaştırın.
Книга уже связана с сайтом. Сначала проверьте её сведения.|The book is already linked to the website. Check its details first.|Kitab artıq saytla əlaqələndirilib. Əvvəlcə məlumatları yoxlayın.|Kitap zaten siteyle eşleştirildi. Önce bilgilerini kontrol edin.
Книга сайта уже связана с другой локальной книгой.|This website book is already linked to another local book.|Saytdakı kitab artıq başqa yerli kitabla əlaqələndirilib.|Sitedeki kitap zaten başka bir yerel kitapla eşleştirildi.
Расхождения|Differences|Fərqlər|Farklar
Сверить данные с сайтом|Compare with website|Saytla müqayisə et|Siteyle karşılaştır
Сверка с сайтом|Compare with website|Saytla müqayisə|Siteyle karşılaştırma
На компьютере:|On computer:|Kompüterdə:|Bilgisayarda:
На сайте:|On website:|Saytda:|Sitede:
Изменения на сайте выполняются в админ-панели. Программа не меняет ссылки на файлы.|Website changes are made in the admin panel. The app does not change file links.|Saytdakı dəyişikliklər idarəetmə panelində edilir. Proqram fayl keçidlərini dəyişmir.|Site değişiklikleri yönetim panelinde yapılır. Uygulama dosya bağlantılarını değiştirmez.
Открыть сайт|Open website|Saytı aç|Siteyi aç
Принять данные сайта|Use website details|Sayt məlumatlarını qəbul et|Site bilgilerini kullan
Применить данные сайта к локальной книге?|Apply website details to the local book?|Sayt məlumatları yerli kitaba tətbiq edilsin?|Site bilgileri yerel kitaba uygulansın mı?
Содержимое файлов не изменится.|File contents will not change.|Faylların məzmunu dəyişməyəcək.|Dosyaların içeriği değişmeyecek.
Сведения обновлены|Details updated|Məlumatlar yeniləndi|Bilgiler güncellendi
Выберите всех авторов, категорию и количество страниц.|Select all authors, category and page count.|Bütün müəllifləri, kateqoriyanı və səhifə sayını seçin.|Tüm yazarları, kategoriyi ve sayfa sayısını seçin.
В локальной книге автор не указан. Сайт пока требует выбрать автора.|The local book has no author. The website currently requires an author selection.|Yerli kitabda müəllif göstərilməyib. Saytda hələ müəllif seçmək tələb olunur.|Yerel kitapta yazar belirtilmemiş. Site şimdilik yazar seçimi gerektiriyor.
Проверить форматы Word|Check Word formats|Word formatlarını yoxla|Word biçimlerini denetle
Проверить Word на сайте|Check Word on website|Saytda Word faylını yoxla|Sitedeki Word dosyasını denetle
Настоящие DOCX:|Real DOCX:|Həqiqi DOCX:|Gerçek DOCX:
Нужно исправить расширение:|Extension correction needed:|Uzantı düzəldilməlidir:|Uzantı düzeltilmeli:
Нужно преобразовать DOC в DOCX:|DOC to DOCX conversion needed:|DOC-u DOCX-ə çevirmək lazımdır:|DOC biçimi DOCX biçimine dönüştürülmeli:
Требуется ручная проверка:|Manual review required:|Əl ilə yoxlama tələb olunur:|Elle kontrol gerekli:
Нет Word:|No Word file:|Word faylı yoxdur:|Word dosyası yok:
Настоящие DOC будут преобразованы через Word или LibreOffice. Исходники сохраняются скрытыми резервными копиями. Проверьте оформление. На сайте ничего не изменится.|Real DOC files will be converted using Word or LibreOffice. Original files are kept as hidden backups. Check formatting. Nothing changes on the website.|Həqiqi DOC faylları Word və ya LibreOffice ilə çevriləcək. Əsli gizli ehtiyat nüsxə kimi saxlanılır. Tərtibatı yoxlayın. Saytda heç nə dəyişməyəcək.|Gerçek DOC dosyaları Word veya LibreOffice ile dönüştürülür. Orijinaller gizli yedek olarak saklanır. Biçimlendirmeyi kontrol edin. Site değişmez.
Закройте документы Word. Сначала проверьте несколько книг. Исходники будут сохранены.|Close Word documents. Test a few books first. Originals will be preserved.|Word sənədlərini bağlayın. Əvvəlcə bir neçə kitabı yoxlayın. Əsllər saxlanacaq.|Word belgelerini kapatın. Önce birkaç kitabı deneyin. Orijinaller korunacak.
Загрузка и проверка файла…|Downloading and checking file…|Fayl endirilir və yoxlanılır…|Dosya indiriliyor ve kontrol ediliyor…
Расширение:|Extension:|Uzantı:|Uzantı:
Формат содержимого:|Content format:|Məzmun formatı:|İçerik biçimi:
Структура распознана.|Structure recognized.|Struktur tanındı.|Yapı tanındı.
Файл на сайте не изменён. При необходимости замените его через редактирование существующей книги в админ-панели.|The website file has not changed. If necessary, replace it by editing the existing book in the admin panel.|Saytdakı fayl dəyişdirilməyib. Lazım gələrsə, admin panelində mövcud kitabı redaktə edərək faylı əvəz edin.|Sitedeki dosya değişmedi. Gerekirse yönetim panelindeki mevcut kitabı düzenleyerek dosyayı değiştirin.
В локальной книге автор не указан. Выберите неизвестного автора на сайте.|The local book has no author. Choose the unknown author on the website.|Yerli kitabda müəllif göstərilməyib. Saytda naməlum müəllifi seçin.|Yerel kitapta yazar belirtilmemiş. Sitede bilinmeyen yazarı seçin.
Для книги без автора выберите неизвестного автора на сайте.|For a book without an author, choose the unknown author on the website.|Müəllifsiz kitab üçün saytda naməlum müəllifi seçin.|Yazarsız kitap için sitede bilinmeyen yazarı seçin.
На сайте уже есть похожая книга. Синхронизируйте каталог и сопоставьте существующую запись:|A similar book exists on the website. Sync the catalog and link the existing record:|Saytda oxşar kitab var. Kataloqu sinxronlaşdırın və mövcud qeydlə uyğunlaşdırın:|Sitede benzer kitap var. Kataloğu eşitleyin ve mevcut kayıtla eşleştirin:
Сначала синхронизируйте каталог и сопоставьте книгу с сайтом.|Sync the catalog and link the book to the website first.|Əvvəlcə kataloqu sinxronlaşdırın və kitabı saytla uyğunlaşdırın.|Önce kataloğu eşitleyin ve kitabı siteyle eşleştirin.
Неизвестный адрес файла Word на сайте.|Unrecognized Word file address on website.|Saytda Word faylının ünvanı tanınmadı.|Sitedeki Word dosyasının adresi tanınmadı.
Не удалось проверить файл Word на сайте.|Could not check the Word file on the website.|Saytda Word faylını yoxlamaq mümkün olmadı.|Sitedeki Word dosyası kontrol edilemedi.
Файл Word на сайте слишком большой или загрузка прервана.|Website Word file too large or download interrupted.|Saytdakı Word faylı çox böyükdür və ya endirmə kəsildi.|Sitedeki Word dosyası çok büyük veya indirme kesildi.

Word не подтвердил закрытие временного документа.|Word did not confirm that the temporary document closed.|Word müvəqqəti sənədin bağlandığını təsdiqləmədi.|Word geçici belgenin kapandığını doğrulamadı.
Word не подтвердил закрытие временного документа. Операция остановлена. Исходник сохранён. Проверьте окна Word.|Word did not confirm closure. Batch stopped. Original preserved. Check Word windows.|Word sənədin bağlandığını təsdiqləmədi. Əməliyyat dayandırıldı. Əsl fayl saxlanıldı. Word pəncərələrini yoxlayın.|Word belgenin kapandığını doğrulamadı. İşlem durduruldu. Orijinal korundu. Word pencerelerini kontrol edin.
Word не завершил преобразование. Операция остановлена. Исходник сохранён. Проверьте окна Word.|Word did not complete conversion. Batch stopped. Original preserved. Check Word windows.|Word çevirməni tamamlamadı. Əməliyyat dayandırıldı. Əsl fayl saxlanıldı. Word pəncərələrini yoxlayın.|Word dönüştürmeyi tamamlamadı. İşlem durduruldu. Orijinal korundu. Word pencerelerini kontrol edin.
Не удалось проверить созданный файл.|Could not verify the generated file.|Yaradılmış faylı yoxlamaq mümkün olmadı.|Oluşturulan dosya doğrulanamadı.

Опубликовано · сверить|Published · review|Dərc edilib · yoxla|Yayınlandı · kontrol et
Неопубликованные|Unpublished|Dərc edilməyib|Yayınlanmamış
Неопубликовано|Unpublished|Dərc edilməyib|Yayınlanmadı
Не найдены на сайте|Not found on website|Saytda tapılmayıb|Sitede bulunamadı
Вид|View|Görünüş|Görünüm
Показать или скрыть боковую панель|Toggle sidebar|Yan paneli göstər və ya gizlət|Kenar çubuğunu göster veya gizle
Показать или скрыть карточку книги|Toggle book details|Kitab məlumatlarını göstər və ya gizlət|Kitap ayrıntılarını göster veya gizle
Обновить локальный каталог|Refresh local catalog|Yerli kataloqu yenilə|Yerel kataloğu yenile
Синхронизировать с сайтом|Sync with website|Saytla sinxronlaşdır|Siteyle eşitle
Фильтры|Filters|Filtrlər|Filtreler
Состояние книги|Book status|Kitabın vəziyyəti|Kitap durumu
Все состояния|All statuses|Bütün vəziyyətlər|Tüm durumlar
По языку|By language|Dilə görə|Dile göre
Последние добавленные|Recently added|Son əlavə edilənlər|Son eklenenler
По дате готовности|By completion date|Hazırlıq tarixinə görə|Tamamlanma tarihine göre
По статусу сайта|By website status|Saytdakı vəziyyətə görə|Site durumuna göre
Сохранить изменения описания перед продолжением?|Save description changes before continuing?|Davam etməzdən əvvəl təsvir dəyişikliklərini saxlamaq istəyirsiniz?|Devam etmeden önce açıklama değişiklikleri kaydedilsin mi?
Не сохранять|Discard|Saxlama|Kaydetme
Действия с файлом|File actions|Fayl əməliyyatları|Dosya işlemleri
Проверить файлы|Check files|Faylları yoxla|Dosyaları kontrol et
Открыть админ-панель|Open admin panel|İdarəetmə panelini aç|Yönetim panelini aç
Не обработано|Not processed|Emal edilməyib|İşlenmedi
Ошибок|Errors|Xətalar|Hatalar

Мастер настройки|Setup assistant|Quraşdırma köməkçisi|Kurulum sihirbazı
Мастер настройки · Библиотека|Setup · Library|Quraşdırma · Kitabxana|Kurulum · Kütüphane
Мастер настройки · Форматы|Setup · Formats|Quraşdırma · Formatlar|Kurulum · Biçimler
Мастер настройки · Подтверждение|Setup · Review|Quraşdırma · Təsdiq|Kurulum · Onay
Добро пожаловать в Book Workflow Manager|Welcome to Book Workflow Manager|Book Workflow Manager-ə xoş gəlmisiniz|Book Workflow Manager uygulamasına hoş geldiniz
Ваша библиотека — ваши файлы.|Your library, your files.|Kitabxananız, fayllarınız.|Kütüphaneniz, dosyalarınız.
Настройте каталог за несколько шагов. Подключение сайта необязательно.|Set up your catalog in a few steps. Website connection is optional.|Kataloqu bir neçə addımda qurun. Sayta qoşulmaq vacib deyil.|Kataloğunuzu birkaç adımda kurun. Site bağlantısı isteğe bağlıdır.
Пример структуры библиотеки|Example library structure|Kitabxana quruluşu nümunəsi|Örnek kütüphane yapısı
Имена папок языков и категорий могут быть вашими. Файлы остаются на диске.|Use your own language and category folder names. Files stay on disk.|Dil və kateqoriya qovluqlarına öz adlarınızı verin. Fayllar diskdə qalır.|Dil ve kategori klasörlerine kendi adlarınızı verin. Dosyalar diskte kalır.
Позже|Later|Sonra|Daha sonra
Начать настройку|Get started|Quraşdırmaya başla|Kuruluma başla
Выберите существующую библиотеку или создайте новую в пустой папке.|Connect an existing library or create a new one in an empty folder.|Mövcud kitabxananı qoşun və ya boş qovluqda yenisini yaradın.|Mevcut kütüphaneyi bağlayın veya boş bir klasörde yenisini oluşturun.
Существующая библиотека|Existing library|Mövcud kitabxana|Mevcut kütüphane
Проверить структуру папок без изменений.|Check the folder structure without modifying it.|Qovluq quruluşunu dəyişmədən yoxlayın.|Klasör yapısını değiştirmeden kontrol edin.
Новая библиотека|New library|Yeni kitabxana|Yeni kütüphane
Создать язык и категорию в пустой папке.|Create a language and category in an empty folder.|Boş qovluqda dil və kateqoriya yaradın.|Boş klasörde dil ve kategori oluşturun.
Выберите папку библиотеки|Choose a library folder|Kitabxana qovluğunu seçin|Kütüphane klasörünü seçin
Язык книг|Book language|Kitabların dili|Kitap dili
Вы можете добавить другие языки и категории позже. Разрозненные файлы добавляются через «+ Книга».|Add more languages and categories later. Use the add-book button for individual files.|Digər dilləri və kateqoriyaları sonra əlavə edin. Ayrı-ayrı fayllar üçün kitab əlavə etmə düyməsindən istifadə edin.|Diğer dilleri ve kategorileri sonra ekleyin. Tek tek dosyalar için kitap ekleme düğmesini kullanın.
Укажите язык и категорию|Enter a language and category|Dil və kateqoriyanı göstərin|Dil ve kategori girin
Отметьте файлы, которые должны быть у готовой книги. Другие поддерживаемые файлы тоже будут видны в карточке.|Select the files a ready book must have. Other supported files will also appear in its details.|Hazır kitab üçün vacib faylları seçin. Digər dəstəklənən fayllar da kartda görünəcək.|Hazır bir kitapta bulunması gereken dosyaları seçin. Diğer desteklenen dosyalar da kartta görünecek.
Форматы можно изменить в настройках в любое время.|Change required formats in Settings at any time.|Formatları istənilən vaxt parametrlərdə dəyişə bilərsiniz.|Biçimleri istediğiniz zaman Ayarlar bölümünden değiştirebilirsiniz.
Проверить папку|Check folder|Qovluğu yoxla|Klasörü kontrol et
Выберите хотя бы один обязательный формат|Choose at least one required format|Ən azı bir vacib format seçin|En az bir zorunlu biçim seçin
Будут созданы только две папки. Книги можно добавить после настройки.|Only two folders will be created. Add your books after setup.|Yalnız iki qovluq yaradılacaq. Kitabları quraşdırmadan sonra əlavə edin.|Yalnızca iki klasör oluşturulacak. Kurulumdan sonra kitapları ekleyin.
Распознано книг|Books recognized|Tanınan kitablar|Tanınan kitaplar
Языки|Languages|Dillər|Diller
Категории|Categories|Kateqoriyalar|Kategoriler
Для новой библиотеки выберите пустую папку.|Choose an empty folder for a new library.|Yeni kitabxana üçün boş qovluq seçin.|Yeni kütüphane için boş bir klasör seçin.
Структура не распознана. Выберите другую папку или создайте библиотеку.|Folder structure not recognized. Choose another folder or create a library.|Qovluq quruluşu tanınmadı. Başqa qovluq seçin və ya kitabxana yaradın.|Klasör yapısı tanınmadı. Başka bir klasör seçin veya kütüphane oluşturun.
Не распознаны папки|Unrecognized folders|Tanınmayan qovluqlar|Tanınmayan klasörler
Файлы вне структуры|Files outside the structure|Quruluşdan kənar fayllar|Yapı dışındaki dosyalar
Подключить распознанную часть. Остальные файлы останутся без изменений.|Connect the recognized part. Unrecognized files will remain untouched.|Tanınan hissəni qoşun. Digər fayllar dəyişməyəcək.|Tanınan bölümü bağla. Diğer dosyalar değiştirilmeyecek.
Подтвердите подключение неполной структуры.|Confirm the partial folder structure.|Natamam quruluşu qoşmağı təsdiqləyin.|Eksik klasör yapısını onaylayın.
Выберите способ настройки.|Choose a setup method.|Quraşdırma üsulunu seçin.|Kurulum yöntemini seçin.
Подключение сайта|Website connection|Sayt bağlantısı|Site bağlantısı
Сохранить текущее подключение|Keep current connection|Cari bağlantını saxla|Mevcut bağlantıyı koru
Не подключать сайт|No website connection|Sayta qoşulma|Site bağlantısı yok
Supabase — только сверка каталога|Supabase — read-only catalog matching|Supabase — yalnız kataloqun tutuşdurulması|Supabase — yalnızca katalog karşılaştırma
Совместимый API — публикация книг|Compatible API — publish books|Uyğun API — kitabları yayımla|Uyumlu API — kitap yayımlama
Сайт можно подключить позже. Публикация доступна только через совместимый API.|Connect a website later. Publishing requires a compatible API.|Saytı sonra qoşa bilərsiniz. Yayım üçün uyğun API tələb olunur.|Siteyi daha sonra bağlayabilirsiniz. Yayımlama uyumlu API gerektirir.
Сохранить и начать|Save and start|Saxla və başla|Kaydet ve başla
Поддерживается только сайт с совместимыми API книг, авторов, категорий и загрузки файлов. Одного адреса произвольного сайта недостаточно.|Only sites with compatible books, authors, categories and upload APIs are supported. An arbitrary website URL is not sufficient.|Yalnız kitab, müəllif, kateqoriya və fayl yükləmə API-ləri uyğun olan saytlar dəstəklənir. Təkcə sayt ünvanı kifayət etmir.|Yalnızca kitap, yazar, kategori ve dosya yükleme API hizmetleri uyumlu siteler desteklenir. Tek başına site adresi yeterli değildir.
В Supabase откройте настройки проекта, скопируйте Project URL и publishable key. Представление должно разрешать чтение опубликованных книг.|In Supabase project settings, copy the Project URL and publishable key. The view must allow reading published books.|Supabase layihə parametrlərində Project URL və publishable key-i kopyalayın. Görünüş yayımlanmış kitabların oxunmasına icazə verməlidir.|Supabase proje ayarlarında Project URL ve publishable key değerlerini kopyalayın. Görünüm yayımlanmış kitapların okunmasına izin vermelidir.
Подключение доступно, но каталог пуст. Проверьте права или добавьте книги.|Connection available, but the catalog is empty. Check permissions or add books.|Bağlantı mövcuddur, lakin kataloq boşdur. İcazələri yoxlayın və ya kitab əlavə edin.|Bağlantı kullanılabilir ancak katalog boş. İzinleri kontrol edin veya kitap ekleyin.

Проверка подключения…|Checking connection…|Bağlantı yoxlanılır…|Bağlantı kontrol ediliyor…
Резервное копирование MEGA|MEGA backup|MEGA ehtiyat nüsxəsi|MEGA yedekleme
Резервная копия|Backup|Ehtiyat nüsxə|Yedek
На паузе|Paused|Fasilədə|Duraklatıldı
ГБ|GB|GB|GB
свободно|free|boş|boş
Использовано|Used|İstifadə olunub|Kullanılan
Свободно|Free|Boş|Boş
Книг в облаке:|Books in cloud:|Buludda kitablar:|Buluttaki kitaplar:
Удалённые в архиве:|Archived deletions:|Arxivdə silinmişlər:|Arşivlenen silmeler:
Последняя проверка:|Last check:|Son yoxlama:|Son kontrol:
Сохраняйте готовые книги в отдельной приватной папке MEGA. Папки языков и категорий будут сохранены.|Back up completed books to a separate private MEGA folder. Language and category folders are preserved.|Hazır kitabları ayrıca şəxsi MEGA qovluğunda saxlayın. Dil və kateqoriya qovluqları qorunur.|Hazır kitapları ayrı bir özel MEGA klasörüne yedekleyin. Dil ve kategori klasörleri korunur.
Установите официальный MEGA CMD.|Install official MEGA CMD.|Rəsmi MEGA CMD proqramını quraşdırın.|Resmî MEGA CMD uygulamasını kurun.
Откройте MEGA CMD и войдите командой|Open MEGA CMD and sign in with|MEGA CMD-ni açın və əmrlə daxil olun|MEGA CMD uygulamasını açın ve komutla giriş yapın
Пароль вводите только в MEGA CMD.|Enter your password only in MEGA CMD.|Şifrəni yalnız MEGA CMD-də daxil edin.|Parolanızı yalnız MEGA CMD içinde girin.
Выберите подключение ниже. Все готовые книги начнут копироваться автоматически.|Connect below. All completed books will start backing up automatically.|Aşağıda qoşulun. Bütün hazır kitablar avtomatik köçürüləcək.|Aşağıdan bağlanın. Tüm hazır kitaplar otomatik yedeklenmeye başlayacak.
Открыть MEGA CMD|Open MEGA CMD|MEGA CMD-ni aç|MEGA CMD aç
Подключить MEGA|Connect MEGA|MEGA-ya qoşul|MEGA bağla
Изменённые файлы и удалённые книги сохраняются в архиве. Они тоже занимают место. Копирование работает, пока приложение открыто.|Changed files and deleted books are kept in the archive. They also use storage. Backups run while the app is open.|Dəyişdirilmiş fayllar və silinmiş kitablar arxivdə saxlanılır. Onlar da yer tutur. Köçürmə proqram açıq olduqda işləyir.|Değiştirilen dosyalar ve silinen kitaplar arşivde tutulur. Bunlar da yer kaplar. Yedekleme uygulama açıkken çalışır.
Восстановить книгу|Restore a book|Kitabı bərpa et|Kitabı geri yükle
Приостановить|Pause|Fasilə ver|Duraklat
Сверить облако|Verify cloud|Buludu yoxla|Bulutu doğrula
Копировать сейчас|Back up now|İndi köçür|Şimdi yedekle
Восстановление доступно, если локальная папка книги отсутствует. Существующие файлы не перезаписываются.|Restore is available when the local book folder is missing. Existing files are never overwritten.|Lokal kitab qovluğu olmadıqda bərpa mümkündür. Mövcud fayllar əvəz edilmir.|Yerel kitap klasörü yoksa geri yükleme yapılabilir. Mevcut dosyaların üzerine yazılmaz.
Книга будет загружена в исходную папку библиотеки.|The book will be downloaded to its original library folder.|Kitab ilkin kitabxana qovluğuna endiriləcək.|Kitap asıl kitaplık klasörüne indirilecek.
Книга восстановлена|Book restored|Kitab bərpa edildi|Kitap geri yüklendi
Восстановить|Restore|Bərpa et|Geri yükle
Архив|Archive|Arxiv|Arşiv
Требуется проверка|Review needed|Yoxlama tələb olunur|Kontrol gerekli
MEGA: операция не подтверждена. Проверьте подключение и облачную папку.|MEGA: operation not confirmed. Check connection and cloud folder.|MEGA: əməliyyat təsdiqlənmədi. Bağlantını və bulud qovluğunu yoxlayın.|MEGA: işlem doğrulanmadı. Bağlantıyı ve bulut klasörünü kontrol edin.
MEGA: требуется проверка. Предыдущие версии сохранены; повторная загрузка заблокирована.|MEGA: review needed. Previous copies are retained; retry blocked.|MEGA: yoxlama tələb olunur. Əvvəlki nüsxələr qorunur; təkrar yükləmə bloklanıb.|MEGA: kontrol gerekli. Önceki kopyalar korunur; yeniden yükleme engellendi.
MEGA: недостаточно свободного места.|MEGA: insufficient free space.|MEGA: boş yer kifayət deyil.|MEGA: boş alan yetersiz.
MEGA: исходная папка библиотеки изменилась или недоступна.|MEGA: source library folder changed or unavailable.|MEGA: ilkin kitabxana qovluğu dəyişib və ya əlçatan deyil.|MEGA: kaynak kitaplık klasörü değişti veya erişilemiyor.
MEGA: аккаунт изменился. Войдите в первоначальный аккаунт.|MEGA: account changed. Sign in to the original account.|MEGA: hesab dəyişib. İlkin hesaba daxil olun.|MEGA: hesap değişti. İlk hesaba giriş yapın.
Установите официальный MEGA CMD и войдите в свой аккаунт.|Install official MEGA CMD and sign in to your account.|Rəsmi MEGA CMD proqramını quraşdırın və hesabınıza daxil olun.|Resmî MEGA CMD uygulamasını kurun ve hesabınıza giriş yapın.
MEGA: обнаружено совпадение имени или изменение в облаке. Файлы не перезаписаны.|MEGA: name conflict or cloud change detected. Files were not overwritten.|MEGA: ad konflikti və ya bulud dəyişikliyi aşkarlandı. Fayllar əvəz edilmədi.|MEGA: ad çakışması veya bulut değişikliği bulundu. Dosyaların üzerine yazılmadı.
MEGA: имя файла или папки не поддерживается.|MEGA: unsupported file or folder name.|MEGA: fayl və ya qovluq adı dəstəklənmir.|MEGA: dosya veya klasör adı desteklenmiyor.
MEGA: не удалось определить объём хранилища.|MEGA: unable to determine storage quota.|MEGA: yaddaş həcmi müəyyən edilmədi.|MEGA: depolama kotası belirlenemedi.
MEGA: неизвестный формат списка файлов.|MEGA: unrecognized file listing format.|MEGA: fayl siyahısının formatı tanınmadı.|MEGA: dosya liste biçimi tanınmadı.
MEGA: операция уже выполняется.|MEGA: operation already running.|MEGA: əməliyyat artıq icra olunur.|MEGA: işlem zaten çalışıyor.
MEGA: книга открыта для редактирования.|MEGA: book open for editing.|MEGA: kitab redaktə üçün açıqdır.|MEGA: kitap düzenlemek için açık.
MEGA: сначала устраните повторяющиеся файлы.|MEGA: resolve duplicate files first.|MEGA: əvvəlcə təkrarlanan faylları düzəldin.|MEGA: önce yinelenen dosyaları düzeltin.
MEGA: исходный файл изменился. Повторная проверка позже.|MEGA: source file changed. Will check again later.|MEGA: ilkin fayl dəyişib. Sonra yenidən yoxlanılacaq.|MEGA: kaynak dosya değişti. Daha sonra yeniden kontrol edilecek.
MEGA: неполное сканирование. Изменения в облаке остановлены.|MEGA: incomplete scan. Cloud changes paused.|MEGA: natamam skan. Buluddakı dəyişikliklər dayandırılıb.|MEGA: eksik tarama. Bulut değişiklikleri durduruldu.
MEGA: папка книги уже существует. Восстановление не перезаписывает файлы.|MEGA: book folder already exists. Restore never overwrites files.|MEGA: kitab qovluğu artıq mövcuddur. Bərpa faylları əvəz etmir.|MEGA: kitap klasörü zaten var. Geri yükleme dosyaların üzerine yazmaz.
PDF: проблемы с текстом|PDF text issues|PDF mətn problemləri|PDF metin sorunları
PDF: нет достаточного текста|PDF: insufficient extractable text|PDF: kifayət qədər çıxarıla bilən mətn yoxdur|PDF: yeterli çıkarılabilir metin yok
PDF: текст доступен не на всех страницах|PDF: text is not available on every page|PDF: bütün səhifələrdə mətn yoxdur|PDF: tüm sayfalarda metin yok
PDF: извлечение текста ограничено|PDF: text extraction is restricted|PDF: mətn çıxarılması məhduddur|PDF: metin çıkarma kısıtlı
PDF: не удалось проверить текстовый слой|PDF: text layer could not be checked|PDF: mətn qatını yoxlamaq olmadı|PDF: metin katmanı denetlenemedi
Проверка текста ожидается|Text check pending|Mətn yoxlaması gözlənilir|Metin denetimi bekleniyor
Текст читается|Text readable|Mətn oxunur|Metin okunabilir
Частично читаемый PDF|Partly readable PDF|Qismən oxunan PDF|Kısmen okunabilir PDF
Нет достаточного текста|Insufficient extractable text|Kifayət qədər mətn yoxdur|Yeterli metin yok
Извлечение текста ограничено|Text extraction restricted|Mətn çıxarılması məhduddur|Metin çıkarma kısıtlı
Не удалось проверить текст|Unable to check text|Mətni yoxlamaq olmadı|Metin denetlenemedi
стр.|pp.|səh.|sf.
Страница сайта добавлена|Website page added|Sayt səhifəsi əlavə edildi|Site sayfası eklendi
Добавить страницу сайта|Add website page|Sayt səhifəsini əlavə et|Site sayfası ekle
Добавить страницу сайта?|Add website page?|Sayt səhifəsi əlavə edilsin?|Site sayfası eklensin mi?
После обложки будет добавлена страница со ссылкой на сайт.|A page linking to the site will be added after the cover.|Üz qabığından sonra sayta keçid olan səhifə əlavə ediləcək.|Kapaktan sonra site bağlantısı olan bir sayfa eklenecek.
В EPUB обнаружено несколько страниц сайта.|Multiple website pages found in EPUB.|EPUB-da bir neçə sayt səhifəsi tapıldı.|EPUB içinde birden fazla site sayfası bulundu.
Страницу сайта нельзя безопасно добавить в EPUB с фиксированной вёрсткой.|The website page cannot be safely added to a fixed-layout EPUB.|Sabit tərtibatlı EPUB-a sayt səhifəsi təhlükəsiz əlavə edilə bilməz.|Sabit düzenli EPUB'a site sayfası güvenle eklenemez.
Не удалось определить первую страницу EPUB.|Could not identify the first EPUB page.|EPUB-un ilk səhifəsini müəyyən etmək olmadı.|EPUB ilk sayfası belirlenemedi.
Сначала вставьте обложку EPUB.|Embed the EPUB cover first.|Əvvəlcə EPUB üz qabığını əlavə edin.|Önce EPUB kapağını ekleyin.
Не удалось проверить страницу сайта в EPUB.|Could not verify the website page in EPUB.|EPUB-da sayt səhifəsi yoxlanıla bilmədi.|EPUB içindeki site sayfası doğrulanamadı.
Укажите HTTPS-адрес сайта без дополнительных путей.|Enter an HTTPS website address without extra paths.|Əlavə yollar olmadan HTTPS sayt ünvanı daxil edin.|Ek yol içermeyen HTTPS site adresi girin.
Текст не читается|Text not readable|Mətn oxunmur|Metin okunamıyor
Отметка EPUB|EPUB branding|EPUB nişanı|EPUB işareti
Добавлять отметку при вставке или замене обложки|Add branding when embedding or replacing a cover|Üz qabığı əlavə edilərkən və ya dəyişdirilərkən nişanı əlavə et|Kapak eklerken veya değiştirirken işareti ekle
Текст отметки|Branding text|Nişanın mətni|İşaret metni
Название библиотеки или любой текст|Library name or custom text|Kitabxananın adı və ya istənilən mətn|Kütüphane adı veya özel metin
Ссылка (необязательно)|Link (optional)|Keçid (istəyə bağlı)|Bağlantı (isteğe bağlı)
Расположение|Placement|Yerləşmə|Konum
После обложки (вторая часть книги)|After the cover (second reading section)|Üz qabığından sonra (ikinci oxu bölməsi)|Kapaktan sonra (ikinci okuma bölümü)
После указанного раздела|After a specified section|Göstərilmiş bölmədən sonra|Belirtilen bölümden sonra
В конце книги|At the end of the book|Kitabın sonunda|Kitabın sonunda
В конце каждого текстового раздела|At the end of every text section|Hər mətn bölməsinin sonunda|Her metin bölümünün sonunda
Номер текстового раздела|Text section number|Mətn bölməsinin nömrəsi|Metin bölüm numarası
В EPUB номера физических страниц зависят от программы чтения и размера шрифта. Повторение доступно в конце каждого текстового раздела, а не на каждой экранной странице.|EPUB page numbers depend on the reader and font size. Repetition is available at the end of each text section, not on every screen page.|EPUB-da səhifə nömrələri oxu proqramından və şrift ölçüsündən asılıdır. Təkrar hər mətn bölməsinin sonunda mümkündür, hər ekran səhifəsində deyil.|EPUB sayfa numaraları okuyucuya ve yazı tipi boyutuna bağlıdır. Tekrarlama her metin bölümünün sonunda mümkündür, her ekran sayfasında değil.
Существующие книги не изменяются автоматически. Отметка не влияет на готовность книги.|Existing books are not modified automatically. Branding does not affect readiness.|Mövcud kitablar avtomatik dəyişdirilmir. Nişan hazırlığa təsir etmir.|Mevcut kitaplar otomatik değiştirilmez. İşaret hazırlık durumunu etkilemez.
Будет добавлена отметка EPUB согласно настройкам.|EPUB branding will be added according to your settings.|EPUB nişanı ayarlara uyğun əlavə ediləcək.|EPUB işareti ayarlara göre eklenecek.
Некорректные настройки отметки EPUB.|Invalid EPUB branding settings.|EPUB nişanı ayarları yanlışdır.|Geçersiz EPUB işareti ayarları.
Введите текст до 300 символов или HTTPS-ссылку.|Enter text up to 300 characters or an HTTPS link.|300 simvoladək mətn və ya HTTPS keçidi daxil edin.|300 karaktere kadar metin veya HTTPS bağlantısı girin.
Введите корректную HTTPS-ссылку.|Enter a valid HTTPS link.|Düzgün HTTPS keçidi daxil edin.|Geçerli bir HTTPS bağlantısı girin.
Не удалось безопасно добавить отметку в раздел EPUB.|Could not safely add branding to the EPUB section.|EPUB bölməsinə nişanı təhlükəsiz əlavə etmək olmadı.|EPUB bölümüne işaret güvenle eklenemedi.
В EPUB нет подходящих текстовых разделов.|No suitable EPUB text sections found.|EPUB-da uyğun mətn bölmələri tapılmadı.|EPUB içinde uygun metin bölümleri bulunamadı.
Раздел EPUB слишком большой для безопасного изменения.|EPUB section is too large to modify safely.|EPUB bölməsi təhlükəsiz dəyişiklik üçün çox böyükdür.|EPUB bölümü güvenli değişiklik için çok büyük.
В EPUB меньше разделов, чем указано в настройках отметки.|EPUB has fewer sections than specified in branding settings.|EPUB-da nişan ayarlarında göstəriləndən daha az bölmə var.|EPUB, işaret ayarlarında belirtilenden daha az bölüm içeriyor.
Не удалось проверить отметку EPUB.|Could not verify EPUB branding.|EPUB nişanı yoxlanıla bilmədi.|EPUB işareti doğrulanamadı.
После титульной страницы|After the title page|Titul səhifəsindən sonra|Başlık sayfasından sonra
Если отдельная титульная страница не найдена, отметка добавляется после обложки.|If no separate title page is found, branding is added after the cover.|Ayrıca titul səhifəsi tapılmasa, nişan üz qabığından sonra əlavə olunur.|Ayrı bir başlık sayfası bulunamazsa işaret kapaktan sonra eklenir.
Остановка после текущей книги…|Stopping after the current book…|Cari kitabdan sonra dayanır…|Geçerli kitaptan sonra durduruluyor…
Восстановление подключения…|Reconnecting…|Bağlantı bərpa olunur…|Bağlantı yeniden kuruluyor…
Проверка облака…|Verifying cloud…|Bulud yoxlanılır…|Bulut doğrulanıyor…
Исправление ошибок…|Repairing errors…|Xətalar düzəldilir…|Hatalar düzeltiliyor…
Копирование…|Backing up…|Köçürülür…|Yedekleniyor…
Копирование прервано|Backup interrupted|Köçürmə dayandı|Yedekleme kesildi
Завершено с ошибками|Completed with errors|Xətalarla tamamlandı|Hatalarla tamamlandı
Копирование завершено|Backup complete|Köçürmə tamamlandı|Yedekleme tamamlandı
Ожидание копирования|Waiting to back up|Köçürmə gözlənilir|Yedekleme bekleniyor
Ошибки резервного копирования|Backup errors|Ehtiyat nüsxə xətaları|Yedekleme hataları
Исправить ошибки MEGA|Repair MEGA errors|MEGA xətalarını düzəlt|MEGA hatalarını düzelt
Перезапустить MEGA CMD|Restart MEGA CMD|MEGA CMD-ni yenidən başlat|MEGA CMD uygulamasını yeniden başlat
Перезапустить|Restart|Yenidən başlat|Yeniden başlat
Это может прервать другие активные загрузки MEGA CMD. Сохранённые облачные файлы не удаляются.|This may interrupt other active MEGA CMD transfers. Saved cloud files are not deleted.|Bu, digər aktiv MEGA CMD yükləmələrini dayandıra bilər. Buludda saxlanmış fayllar silinmir.|Bu işlem diğer etkin MEGA CMD aktarımlarını kesebilir. Bulutta saklanan dosyalar silinmez.
MEGA CMD не отвечает. Копирование будет продолжено после восстановления подключения.|MEGA CMD is not responding. Backup will continue after reconnection.|MEGA CMD cavab vermir. Bağlantı bərpa olunduqdan sonra köçürmə davam edəcək.|MEGA CMD yanıt vermiyor. Bağlantı yeniden kurulduktan sonra yedekleme devam edecek.
Дополнительные файлы Word|Additional Word files|Əlavə Word faylları|Ek Word dosyaları
Сохраняются в MEGA, но не публикуются на сайт.|Backed up to MEGA, not published to the website.|MEGA-da saxlanılır, saytda dərc edilmir.|MEGA üzerinde yedeklenir, sitede yayımlanmaz.
PDF · Продолжить|PDF · Resume|PDF · Davam et|PDF · Devam et
PDF · Приостановить|PDF · Pause|PDF · Fasilə ver|PDF · Duraklat
Проверка текста PDF|PDF text check|PDF mətn yoxlaması|PDF metin kontrolü
Продолжить проверку текста PDF|Resume PDF text checks|PDF mətn yoxlamasını davam etdir|PDF metin kontrolüne devam et
Приостановить проверку текста PDF после текущего файла|Pause PDF text checks after the current file|Cari fayldan sonra PDF mətn yoxlamasını dayandır|Geçerli dosyadan sonra PDF metin kontrolünü duraklat
"""
LANGS=("en","az","tr")
TABLE={lang:{} for lang in LANGS}
for row in ROWS.splitlines():
    if not row.strip(): continue
    ru,*values=row.split("|")
    for lang,value in zip(LANGS,values):
        TABLE[lang][ru]=value

# Match whole Russian words; longest phrases first. One pass prevents cascades.
@lru_cache(maxsize=4)
def translation_pattern(lang):
    table=TABLE.get(lang,{})
    if not table: return None
    return re.compile("|".join(
        (r"(?<![А-Яа-яЁё])" if re.match(r"[А-Яа-яЁё]",k) else "")+re.escape(k)+
        (r"(?![А-Яа-яЁё])" if re.search(r"[А-Яа-яЁё]$",k) else "")
        for k in sorted(table,key=len,reverse=True)))

def translate(text,lang):
    pattern=translation_pattern(lang)
    return pattern.sub(lambda m:TABLE[lang][m.group()],text) if pattern else text

APP_ICON_BASE64 = (
    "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"
    "1TeeUugt5HDB/CX40CVX4FhvD7v9iX5TWBZBZGKMbmzGn9zwEVhrGQDo1EfVFlfWwgwAAMA5iXkCYJ0EAABhFOHGi94DT2s+DY3o"
    "HWil0dXbg4sXLcXcaTOQK+TZEEinmgIKNRMAxDl2wNTJaCYfhThj8lRcsGAx+gp5aMUbGdE7sc4ilUjifee+G2EUcRaATnVUXZGR"
    "V2VmAKDTfMXqYPQvCrlCiPcsvQDTxk9CGEdc0SEa4GenEIe46ryLMLZ5VP9zBYhOcgYghdbWQa/XlZkBgL2RZaIeUmdxFuD8+YsQ"
    "GRZ/ogHfA0VQCENMndCCOVNmIF8IeTgQnUQtLZ4GCIfMwl0do9vbB/c0wAotAYAbxOvgBhbGIaaMm4A5U2ZwGpPoRPOzc/C1j3Pm"
    "LIBhPzSd2ljMs2E06G+gykRS4THA9cBYi3QiiXHNoxEbwwBAdIK0Upg0dhxiG/Ni0ClmgMHHOSl6+wwHQWwMTp88Bb6nwSMdiE50"
    "HCQI4xjTxk9EY7IBlr3RVGUYAOg337xMhLnTTkMqkeTNi+gkQnQYRZg9ZQaaUmkYy2UAYgCgGruBcfRPdCqzABHPzyAGAKrNGxgR"
    "8TNEDABERETEAEBEREQMAERERMQAQERERAwARERExABAREREDABERETEAEBEREQMAERERMQAQERERAwARERExABAREREDABERETE"
    "AEBEREQMAERERAwARERExABAREREDABERETEAEBEREQMAERERMQAQERERAwARERExABAREREDABERETEAEBEREQMAERERMQAQERE"
    "RAwARERExABAREREDABERETEAEBEREQMAERERAwARERExABAREREDABERETEAEBEREQMAERERMQAQERERAwARERExABAREREDABE"
    "RETEAEBEREQMAERERMQAQERERAwARERExABAVH1c6RfxmhJVE4+XgKgCBco5WGvhaQ0lAgCIrYW1FqX/Sid1XQGtFLQqjl2sczDG"
    "QCkF4YUlYgAgGk7WWiSCAOlEEsd6uhHHMRwcmlINSCUSsNYxBJxk8VdK0JvPoTefg0AQ+D7GNo9Gb74PYRRBKU5qEjEAEA0DYw2a"
    "Ug3Ysnc37nn6cTzbsRo9+RyMNVh42kxMHTcRkYkgYAI44QAAh8DzsXnvLmzesxNKKYxpbMbFi8/GBy9+DyaOGY/efB+00rxYRAwA"
    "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"
    "pivvvcrFkv7qNevUSBJWAQAADihjjJIs1btf+2YV41i+dZpwAwABAIAWfPiSVC6UGAgAwEFTLvI5BAAEAAAOCGZcAAAH9XPI8zkE"
    "AAQAAAAAAACAAAAAAAAAAAIAAAAAAABAAAAAAAAAAAgAAAAAAAAAAQAAAAAAACAAAAAAAAAABAAAAAAAAIAAAAAAAAAAEAAAAAAA"
    "AEAAAAAAAAAACAAAAAAAAAABAAAAAAAAIAAAAAAAAAAEAAAAAAAAgAAAAAAAAAAQAAAAAAAAAAIAAAAAAAAIAAAAAAAAAAEAAAAA"
    "AAAgAAAAAAAAAAQAAAAAAACAAAAAAAAAABAAAAAAAAAAAgAAAAAAAEAAAAAAAAAACAAAAAAAACAAAAAAAAAABAAAAAAAAIAAAAAA"
    "AAAAEAAAAAAAAAACAAAAAAAAQAAAAAAAAAAIAAAAAAAAAAEAAAAAAAAEAAAAAAAAgAAAAAAAAAAQAAAAAAAAAAIAAAAAAABAAAAA"
    "AAAAAAgAAAAAAAAAAQAAAAAAACAAAAAAAACAAAAAAAAAABAAAAAAAAAAAgAAAAAAAEAAAAAAAAAACAAAAAAAAAABAAAAAAAAIAAA"
    "AAAAAAAEAAAAAAAAgAAAAAAAAAACAAAAAAAAQAAAAAAAAAAIAAAAAAAAAAEAAAAAAAAgAAAAAAAAAAQAAAAAAACAAAAAAAAAABAA"
    "AAAAAABAAAAAAAAAAAgAAAAAAAAAAQAAAAAAACAAAAAAAAAABAAAAAAAAIAAAAAAAAAAEAAAAAAAAAACAAAAAAAACAAAAAAAAAAB"
    "AAAAAAAAIAAAAAAAAAAEAAAAAAAAgAAAAAAAAAAQAAAAAAAAAAIAAAAAAABAAAAAAAAAAAgAAAAAAAAgAAAAAAAAAAQAAAAAAACA"
    "AAAAAAAAABAAAAAAAAAAAgAAAAAAAEAAAAAAAAAACAAAAAAAAAABAAAAAAAABAAAAAAAAIAAAAAAAAAAEAAAAAAAAAACAAAAAAAA"
    "QAAAAAAAAAAIAAAAAAAAAAEAAAAAAAAgAAAAAAAAgAAAAAAAAAAQAAAAAAAAAAIAAAAAAABAAAAAAAAAAAgAAAAAAADA/hcxBACA"
    "VhJCUJBkGApMh+t58lo2hisaAEAAAADAZKEUlGW52kolOevkg9evJAGTPzbGTPx/YIpcu7/uWjVGssaqmaVqJoniiMcyAAABAABg"
    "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"
    "0KrFv5FkrFUIQVmWy5iJPfohBCVJpqOOOESLjzxM49Wa+pct0ry+WUrSfE8PhN1/Ru69qrX6xHr6IO3en797ll37cYR2fw9PplZv"
    "7vWjib9Xe1t5z8+ccsIxetaJqyVjlKaZbrrlZ7LWamy8qp/ctlGRc5KRnLUKQXLOyk6OGdsFABAAAAAATANGUprn6m7vUCGK9Z7P"
    "flQXX/kFze7s1uzObuU+b9nZYGOMrDXKslyNak1RHKm3q1PNJNGhC+bplBOOVrVW16yebvV0d8p7r2aSamy89rgVAnuzu4tws38L"
    "/qfLWvOEV1WTzQcn5JNBRpj8r886cfXk9oFUSxctVLlU0H0PPqwbfzqqtnJJ49Waxqs1FeJYxWIs7wkCABAAAAAAtKwQglKfq7ej"
    "SzduvE1X/fB6/fu3rtbCufOVea/ct9bRfruL9d2FapZlqjeamtXTrWWLj1S5VNSzTlytLMtkrZWzVr09XcqyXLvGqxOz7MY8VuRP"
    "I3sCjckfV2v1PT0EDl3QJwWpp7tLq5YtUrFY1B2/uEf33PeQxsZruvveB1QsFlSIo187zgBAAAAAADBVi0FJmfcqRJH6enr15e9+"
    "W2+7+O9ljFFfd6+SrLU6/Ftr9uzHz3KvYiFWlk3sgV++5EiVigUtOuJQJWmqRpJOHNPn/Z5ZcWOM3DQs+n/zmD32/SZJ+rigoNFs"
    "aumRh2v1yiXasm2HNj2yRbvGxvXDDbcqjiI1kkRGRsViLMk8bqUBAAIAAAAATCFpnquzrU2PbN+qq354vYY++zF1tnUodk5pnrfM"
    "Xv/dR9vVG02l6URHfuesjlm5VEctPFQKQe1tZaVZNtGozxrZJ3Tqx6+Ow54TDHamKhWLWrn0KCVpppVLj1K9kWjkBxskSfc9+LC8"
    "9yqXSxNHELIiACAAAAAAwNSRpIl6Orr04NbNuuAf/kr3PPyg+rp75UNQ1gLF/+7O+nmeK8+DsizTicf1qxDHWrHkSM2e1aNGM1EI"
    "Xt4HVWv1JzTqw1MdZ+fM48awWCyqWCzq9849U8F73XTrHZKkDbf8TLVaQ1HkFEVOrAoACAAAAABwEIUQJGN06Jx5uuOBe/SGf3y3"
    "Htm2RfN6ZyttkSX/zlrVG03lPldbW1lHHj5fp5xwjHq6O1UqFlSrNzQ2Xn3c8XvWUvj/bkGAZMzEGO4u6uv1poyRTjy2X8YYLV10"
    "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"
    "Xl9ytAkgABIAQFM+b729r3zm3kDZ2oVf/vhSmy8uTibKzhpnX/7c9cYY443TXB+Yb7xcTQAAAPCWgn9vwsC41O0wxv+/3hlrrH/F"
    "3MV576KONhscOnzf07fdPz4dcyIAJACAljHVzOZlA5K6XtF48Fe5+A+vmcsIAgCA42JY0uzZirORysDK1RNvfA4jtS/c7H9VvyQA"
    "JAAA/Co9PUH3ZOPBVzN/cL7v46gbAABQB1ON936V/q/1Z5TsAyQAAPBMAwCA5kdwDwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADAL/v/AXTJLZqkNnUOAAAAAElF"
    "TkSuQmCC"
)

def generate(source,target):
    src=Path(source).read_text(encoding="utf-8")
    target=Path(target);target.mkdir(parents=True,exist_ok=True)
    for lang in ("ru",*LANGS):
        translated=translate(src,lang).replace('<html lang="ru">','<html lang="'+lang+'">')
        (target/("index-"+lang+".html")).write_text(translated,encoding="utf-8")
    (target/"translations.json").write_text(json.dumps(TABLE,ensure_ascii=False),encoding="utf-8")
    (target/"AppIcon.icns").write_bytes(base64.b64decode(APP_ICON_BASE64))

if __name__=="__main__":generate(sys.argv[1],sys.argv[2])
