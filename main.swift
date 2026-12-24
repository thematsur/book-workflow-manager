import Cocoa
import WebKit
import PDFKit

final class AppDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var language: String = "en"
    var loginWindow: NSWindow?
    var loginWeb: WKWebView?
    var loginOrigin: String?
    var loginStore: WKWebsiteDataStore?
    func validOrigin(_ raw:String) -> String? {
        guard let u=URLComponents(string:raw), u.scheme=="https", let host=u.host,
              !host.isEmpty, u.user==nil, u.password==nil, u.port==nil,
              (u.path.isEmpty || u.path=="/"), u.query==nil, u.fragment==nil,
              host.range(of:"^[A-Za-z0-9.-]+$",options:.regularExpression) != nil else { return nil }
        return "https://"+host.lowercased()
    }
    func login(_ id:String,_ origin:String) {
        guard let url=URL(string:origin+"/admin/books") else { failure(id,t("Укажите HTTPS-адрес сайта без пути."));return }
        if origin != loginOrigin || loginWeb == nil {
            loginWindow?.close()
            let config=WKWebViewConfiguration()
            // Never attach the local filesystem bridge to remote content.
            let store=WKWebsiteDataStore.nonPersistent()
            config.websiteDataStore=store
            let view=WKWebView(frame:.zero,configuration:config)
            view.navigationDelegate=self
            let panel=NSWindow(contentRect:NSRect(x:0,y:0,width:950,height:660),styleMask:[.titled,.closable,.resizable,.miniaturizable],backing:.buffered,defer:false)
            panel.title=t("Вход на сайт")+" — "+origin
            panel.isReleasedWhenClosed=false
            panel.contentView=view
            panel.center()
            loginWindow=panel;loginWeb=view;loginOrigin=origin;loginStore=store
            view.load(URLRequest(url:url))
        } else { loginWeb?.load(URLRequest(url:url)) }
        loginWindow?.makeKeyAndOrderFront(nil)
        respond(id,["ok":true])
    }
    lazy var translations: [String:[String:String]] = {
        guard let url = Bundle.main.url(forResource:"translations",withExtension:"json"),
              let data = try? Data(contentsOf:url),
              let all = try? JSONSerialization.jsonObject(with:data) as? [String:[String:String]] else { return [:] }
        return all
    }()
    func t(_ value:String) -> String { translations[language]?[value] ?? value }
    func loadPage() {
        if let page = Bundle.main.url(forResource:"index-"+language,withExtension:"html") {
            web.loadFileURL(page,allowingReadAccessTo:page.deletingLastPathComponent())
        }
    }
    let worker = DispatchQueue(label: "org.bookworkflow.manager.worker", qos: .userInitiated)
    var dataURL: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Book Workflow Manager", isDirectory: true)
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        let preferred = UserDefaults.standard.string(forKey:"uiLanguage") ?? (FileManager.default.fileExists(atPath:dataURL.appendingPathComponent("catalog.sqlite3").path) ? "ru" : String(Locale.preferredLanguages.first?.prefix(2) ?? "en"))
        language = ["ru","en","az","tr"].contains(preferred) ? preferred : "en"
        buildMenu()
        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "bookWorkflow")
        web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1260, height: 780),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Book Workflow Manager"
        window.minSize = NSSize(width: 900, height: 560)
        window.contentView = web
        window.isReleasedWhenClosed = false
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        loadPage()
    }
    // All commands live in the native macOS menu bar, not in the library sidebar.
    func buildMenu() {
        let menu = NSMenu()
        func submenu(_ title:String) -> NSMenu {
            let item=NSMenuItem(title:title,action:nil,keyEquivalent:"")
            let sub=NSMenu(title:title)
            item.submenu=sub
            menu.addItem(item)
            return sub
        }
        func command(_ sub:NSMenu,_ title:String,_ identifier:String,_ key:String="") {
            let item=NSMenuItem(title:t(title),action:#selector(nativeMenuAction(_:)),keyEquivalent:key)
            item.target=self
            item.representedObject=identifier
            sub.addItem(item)
        }
        let appMenu=submenu("Book Workflow Manager")
        command(appMenu,"О программе","about")
        command(appMenu,"Проверить обновления","update")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle:t("Выйти из Book Workflow Manager"),action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let file=submenu(t("Файл"))
        command(file,"Добавить книгу","add","n")
        command(file,"Выбрать папку библиотеки","choose","o")
        file.addItem(NSMenuItem.separator())
        command(file,"Экспорт книг в ZIP","export-zip")
        command(file,"Экспорт сведений","export")
        command(file,"Импорт сведений","import")
        let edit=submenu(t("Правка"))
        edit.addItem(withTitle:t("Отменить"),action:Selector(("undo:")),keyEquivalent:"z")
        edit.addItem(withTitle:t("Повторить"),action:Selector(("redo:")),keyEquivalent:"Z")
        edit.addItem(withTitle:t("Вырезать"),action:#selector(NSText.cut(_:)),keyEquivalent:"x")
        edit.addItem(withTitle:t("Копировать"),action:#selector(NSText.copy(_:)),keyEquivalent:"c")
        edit.addItem(withTitle:t("Вставить"),action:#selector(NSText.paste(_:)),keyEquivalent:"v")
        edit.addItem(withTitle:t("Выделить всё"),action:#selector(NSText.selectAll(_:)),keyEquivalent:"a")
        let catalog=submenu(t("Каталог"))
        command(catalog,"Обновить каталог","refresh","r")
        command(catalog,"Добавить язык или категорию","hierarchy")
        command(catalog,"Синхронизировать","sync")
        command(catalog,"Действия с книгами","bulk")
        command(catalog,"Автоисправление","auto-fix")
        command(catalog,"Создать недостающие PDF","create-pdfs")
        command(catalog,"История изменений","history")
        command(catalog,"Статистика файлов","file-stats")
        command(catalog,"Авторы","authors")
        let settings=submenu(t("Настройки"))
        command(settings,"Выбрать папку библиотеки","choose")
        command(settings,"Интеграции","integrations")
        command(settings,"Обязательные форматы","formats")
        command(settings,"Язык интерфейса","language")
        command(settings,"Оформление","theme")
        let help=submenu(t("Помощь"))
        command(help,"Проверить обновления","update")
        command(help,"Репозиторий GitHub","github")
        command(help,"О программе","about")
        NSApp.mainMenu=menu
        NSApp.helpMenu=help
    }
    @objc func nativeMenuAction(_ sender:NSMenuItem) {
        guard let identifier=sender.representedObject as? String else { return }
        if identifier=="github" {
            if let url=URL(string:"https://github.com/thematsur/book-workflow-manager") { NSWorkspace.shared.open(url) }
            return
        }
        // Serialize the fixed command name rather than injecting user-controlled source.
        guard let json=try? JSONSerialization.data(withJSONObject:[identifier],options:[]),
              let argument=String(data:json,encoding:.utf8) else { return }
        web?.evaluateJavaScript("window.nativeMenu && window.nativeMenu.apply(null, \(argument))",completionHandler:nil)
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = navigationAction.request.url
        if webView === loginWeb {
            // A separate ephemeral login view; no local file loads, no cross-origin navigation.
            let allowed = url?.scheme == "https" && url?.host?.lowercased() == loginOrigin.flatMap { URL(string:$0)?.host?.lowercased() } && url?.port == nil && url?.user == nil && url?.password == nil
            decisionHandler(allowed ? .allow : .cancel)
            return
        }
        let bundled = Bundle.main.url(forResource: "index-"+language, withExtension: "html")
        decisionHandler(url?.isFileURL == true && url?.standardizedFileURL == bundled?.standardizedFileURL ? .allow : .cancel)
    }
    func respond(_ id: String, _ payload: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: [id, payload], options: []),
              let json = String(data: data, encoding: .utf8) else { return }
        web.evaluateJavaScript("window.nativeResponse.apply(null, \(json))", completionHandler: nil)
    }
    func failure(_ id: String, _ message: String) { respond(id, ["ok": false, "error": message]) }

    func respondProgress(_ id:String,_ payload:[String:Any]) {
        guard let bytes=try? JSONSerialization.data(withJSONObject:[id,payload],options:[]),
              let json=String(data:bytes,encoding:.utf8) else { return }
        web.evaluateJavaScript("window.nativeProgress && window.nativeProgress.apply(null, \(json))",completionHandler:nil)
    }
    func backend(_ body: [String: Any], progress: @escaping ([String:Any])->Void) throws -> [String: Any] {
        guard let script = Bundle.main.url(forResource: "manager", withExtension: "py"),
              let pythonFile = Bundle.main.url(forResource: "python-path", withExtension: "txt") else {
            throw NSError(domain: "BookWorkflow", code: 10, userInfo: [NSLocalizedDescriptionKey:t("Не найден модуль обработки файлов.")])
        }
        let python = try String(contentsOf: pythonFile, encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines)
        guard FileManager.default.isExecutableFile(atPath: python) else {
            throw NSError(domain:"BookWorkflow",code:11,userInfo:[NSLocalizedDescriptionKey:t("Python 3 не найден. Повторите установку.")])
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: python)
        process.arguments = ["-B", script.path, dataURL.path]
        var environment = ProcessInfo.processInfo.environment
        environment["PYTHONIOENCODING"] = "UTF-8"
        environment["BWM_PDF_VALIDATOR"] = Bundle.main.executablePath
        process.environment = environment
        let input = Pipe(), output = Pipe()
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle(forWritingAtPath: "/dev/null")
        let data = try JSONSerialization.data(withJSONObject: body, options: [])
        try process.run()
        input.fileHandleForWriting.write(data)
        input.fileHandleForWriting.closeFile()
        var result=Data()
        if body["action"] as? String == "api_sync" {
            var buffer=Data()
            while true {
                let chunk=output.fileHandleForReading.availableData
                if chunk.isEmpty { break }
                buffer.append(chunk)
                while let end=buffer.firstIndex(of:10) {
                    let line=Data(buffer[..<end])
                    buffer.removeSubrange(...end)
                    if let object=(try? JSONSerialization.jsonObject(with:line,options:[])) as? [String:Any],
                       let event=object["progressEvent"] as? [String:Any] {
                        progress(event)
                    } else if !line.isEmpty { result=line }
                }
            }
            if !buffer.isEmpty { result=buffer }
        } else {
            result=output.fileHandleForReading.readDataToEndOfFile()
        }
        process.waitUntilExit()
        guard let response = try JSONSerialization.jsonObject(with: result, options: []) as? [String:Any] else {
            throw NSError(domain:"BookWorkflow",code:12,userInfo:[NSLocalizedDescriptionKey:t("Модуль обработки вернул неверный ответ.")])
        }
        return response
    }
    func dispatchBackend(_ id: String, _ body: [String: Any]) {
        worker.async {
            do {
                var enriched = body
                enriched["uiLanguage"] = self.language
                if body["action"] as? String == "api_sync" { enriched["emitProgress"]=true }
                let response = try self.backend(enriched) { event in
                    DispatchQueue.main.async { self.respondProgress(id,event) }
                }
                DispatchQueue.main.async {
                    var result = response
                    if let pdfPath=result.removeValue(forKey:"pdfPath") as? String {
                        result["pages"]=PDFDocument(url:URL(fileURLWithPath:pdfPath))?.pageCount ?? 0
                    }
                    if let path=result.removeValue(forKey:"trashPath") as? String, (result["ok"] as? Bool)==true {
                        do {
                            try FileManager.default.trashItem(at:URL(fileURLWithPath:path),resultingItemURL:nil)
                        } catch { result=["ok":false,"error":error.localizedDescription] }
                    }
                    if let path = result["installPath"] as? String, (result["ok"] as? Bool) == true {
                        if NSWorkspace.shared.open(URL(fileURLWithPath:path)) {
                            self.respond(id, result)
                            NSApp.terminate(nil)
                            return
                        }
                        result = ["ok":false,"error":self.t("Открыть установщик не удалось.")]
                    }
                    if let path = result["openPath"] as? String, (result["ok"] as? Bool) == true {
                        if !NSWorkspace.shared.open(URL(fileURLWithPath:path)) {
                            result = ["ok":false,"error":self.t("Не удалось открыть файл или папку.")]
                        }
                    }
                    self.respond(id,result)
                }
            } catch {
                DispatchQueue.main.async { self.failure(id,error.localizedDescription) }
            }
        }
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.webView === web, message.frameInfo.isMainFrame, let body=message.body as? [String:Any],
              let id=body["id"] as? String, let action=body["action"] as? String else { return }
        switch action {
        case "site_login":
            guard let raw=body["url"] as? String,let origin=validOrigin(raw) else {failure(id,t("Укажите HTTPS-адрес сайта без пути."));return}
            login(id,origin)
        case "site_logout":
            loginWindow?.close();loginWindow=nil;loginWeb=nil;loginStore=nil;loginOrigin=nil
            respond(id,["ok":true])
        case "api_sync","publish_prepare","publish_run":
            guard let store=loginStore,let origin=loginOrigin,let host=URL(string:origin)?.host else {failure(id,t("Войдите в админ-панель сайта."));return}
            store.httpCookieStore.getAllCookies { cookies in
                DispatchQueue.main.async {
                    // Cookies remain in memory and go only to the configured API process.
                    let allowed=cookies.filter { c in
                        let domain=c.domain.lowercased()
                        return (domain==host || domain=="."+host || (domain.hasPrefix(".") && host.hasSuffix(domain))) && (c.expiresDate == nil || c.expiresDate! > Date())
                    }
                    var request=body
                    request["sessionOrigin"]=origin
                    request["sessionCookies"]=allowed.map { c in ["name":c.name,"value":c.value,"domain":c.domain,"path":c.path] }
                    self.dispatchBackend(id,request)
                }
            }
        case "set_language":
            guard let next=body["language"] as? String, ["ru","en","az","tr"].contains(next) else { return }
            language=next
            UserDefaults.standard.set(next,forKey:"uiLanguage")
            respond(id,["ok":true])
            buildMenu()
            loadPage()
        case "choose_root":
            let panel=NSOpenPanel()
            panel.title=t("Выберите общую папку с папками языков")
            panel.canChooseDirectories=true; panel.canChooseFiles=false; panel.allowsMultipleSelection=false
            if panel.runModal() == .OK, let url=panel.url {
                dispatchBackend(id,["action":"set_root","source":url.path])
            } else { respond(id,["ok":true,"cancelled":true]) }
        case "choose_file":
            let types:[String:[String]]=["pdf":["pdf"],"docx":["docx","doc"],"epub":["epub"],"jpg":["jpg","jpeg"],"png":["png"],"txt":["txt"]]
            guard let kind=body["kind"] as? String, kind.range(of:"^[a-z0-9]{1,10}$",options:.regularExpression) != nil else { failure(id,t("Неизвестный формат.")); return }
            let panel=NSOpenPanel()
            panel.title=t("Выберите готовый файл")
            panel.canChooseDirectories=false; panel.canChooseFiles=true; panel.allowsMultipleSelection=false
            panel.allowedFileTypes=types[kind] ?? [kind]
            panel.directoryURL=FileManager.default.urls(for:.downloadsDirectory,in:.userDomainMask).first
            if panel.runModal() == .OK, let url=panel.url { respond(id,["ok":true,"source":url.path,"name":url.lastPathComponent]) }
            else { respond(id,["ok":true,"cancelled":true]) }
        case "choose_files":
            let formats=(body["formats"] as? [String] ?? []).filter { $0.range(of:"^[a-z0-9]{1,10}$",options:.regularExpression) != nil }
            let panel=NSOpenPanel()
            panel.title=t("Выберите файлы книги")
            panel.canChooseDirectories=false; panel.canChooseFiles=true; panel.allowsMultipleSelection=true
            panel.allowedFileTypes=Array(Set(formats+["pdf","docx","doc","epub","jpg","jpeg","png","txt"]))
            panel.directoryURL=FileManager.default.urls(for:.downloadsDirectory,in:.userDomainMask).first
            if panel.runModal() == .OK {
                let files=panel.urls.map { ["source":$0.path,"name":$0.lastPathComponent] }
                respond(id,["ok":true,"files":files])
            } else { respond(id,["ok":true,"cancelled":true]) }
        case "choose_zip":
            let panel=NSSavePanel()
            panel.title=t("Экспорт книг в ZIP")
            panel.nameFieldStringValue="Book Workflow Manager.zip"
            panel.allowedFileTypes=["zip"]
            panel.canCreateDirectories=true
            if panel.runModal() == .OK, let url=panel.url { respond(id,["ok":true,"target":url.path]) }
            else { respond(id,["ok":true,"cancelled":true]) }
        case "choose_backup":
            let panel=NSOpenPanel()
            panel.title=t("Выберите резервную копию сведений")
            panel.canChooseDirectories=false; panel.canChooseFiles=true; panel.allowsMultipleSelection=false
            panel.allowedFileTypes=["json"]
            if panel.runModal() == .OK, let url=panel.url { respond(id,["ok":true,"source":url.path]) }
            else { respond(id,["ok":true,"cancelled":true]) }
        case "save_backup":
            guard let text=body["text"] as? String, let bytes=text.data(using:.utf8) else { failure(id,t("Нет данных."));return }
            let panel=NSSavePanel()
            panel.title=t("Сохранить резервную копию сведений каталога")
            panel.nameFieldStringValue="Book Workflow Manager backup.json"
            panel.allowedFileTypes=["json"]
            if panel.runModal() == .OK,let url=panel.url {
                do { try bytes.write(to:url,options:.atomic); respond(id,["ok":true,"saved":true]) }
                catch { failure(id,error.localizedDescription) }
            } else { respond(id,["ok":true,"saved":false]) }
        default: dispatchBackend(id,body)
        }
    }
}
// Non-GUI mode for validating an exported PDF before it enters the library.
if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--validate-pdf" {
    if let pdf = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[2])),
       !pdf.isLocked, pdf.pageCount > 0, pdf.page(at: 0) != nil, pdf.page(at: pdf.pageCount - 1) != nil {
        exit(0)
    }
    exit(1)
}
let delegate = AppDelegate()
let app = NSApplication.shared
app.delegate = delegate
app.run()
