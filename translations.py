"""Build localized UI pages from the Russian source template."""
import json
from pathlib import Path
import re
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
"""
LANGS=("en","az","tr")
TABLE={lang:{} for lang in LANGS}
for row in ROWS.splitlines():
    if not row.strip(): continue
    ru,*values=row.split("|")
    for lang,value in zip(LANGS,values):
        TABLE[lang][ru]=value

# Match whole Russian words; longest phrases first. One pass prevents cascades.
def translate(text,lang):
    table=TABLE.get(lang,{})
    if not table:return text
    pattern="|".join(
        (r"(?<![А-Яа-яЁё])" if re.match(r"[А-Яа-яЁё]",k) else "")+re.escape(k)+
        (r"(?![А-Яа-яЁё])" if re.search(r"[А-Яа-яЁё]$",k) else "")
        for k in sorted(table,key=len,reverse=True))
    # The demo book language names are intentionally retained, including Russian.
    return re.sub(pattern,lambda m:table[m.group()],text)

def generate(source,target):
    src=Path(source).read_text(encoding="utf-8")
    target=Path(target);target.mkdir(parents=True,exist_ok=True)
    for lang in ("ru",*LANGS):
        translated=translate(src,lang).replace('<html lang="ru">','<html lang="'+lang+'">')
        (target/("index-"+lang+".html")).write_text(translated,encoding="utf-8")
    (target/"translations.json").write_text(json.dumps(TABLE,ensure_ascii=False),encoding="utf-8")

if __name__=="__main__":generate(sys.argv[1],sys.argv[2])
