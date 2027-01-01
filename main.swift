import Foundation
import Darwin
import PDFKit
import ImageIO
import CoreGraphics
#if !BWM_HELPER
import Cocoa
import WebKit

final class AppDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate, NSWindowDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var language: String = "en"
    var loginWindow: NSWindow?
    var loginWeb: WKWebView?
    var loginOrigin: String?
    var loginStore: WKWebsiteDataStore?
    // Related windows share only the isolated website session, not the app bridge.
    private var loginPopups: [ObjectIdentifier:NSWindow] = [:]
    private func isSiteView(_ view:WKWebView) -> Bool {
        return view === loginWeb || loginPopups[ObjectIdentifier(view)] != nil
    }
    private func allowedSiteURL(_ url:URL?) -> Bool {
        guard let url=url,let origin=loginOrigin,
              let host=URL(string:origin)?.host?.lowercased() else { return false }
        return url.scheme=="https" && url.host?.lowercased()==host && url.port==nil && url.user==nil && url.password==nil
    }
    private func closeSitePopups() {
        let panels=Array(loginPopups.values)
        loginPopups.removeAll()
        for panel in panels { panel.close() }
    }
    func windowWillClose(_ notification:Notification) {
        if let panel=notification.object as? NSWindow,let view=panel.contentView as? WKWebView {
            loginPopups.removeValue(forKey:ObjectIdentifier(view))
        }
    }
    func validOrigin(_ raw:String) -> String? {
        guard let u=URLComponents(string:raw), u.scheme=="https", let host=u.host,
              !host.isEmpty, u.user==nil, u.password==nil, u.port==nil,
              (u.path.isEmpty || u.path=="/"), u.query==nil, u.fragment==nil,
              host.range(of:"^[A-Za-z0-9.-]+$",options:.regularExpression) != nil else { return nil }
        return "https://"+host.lowercased()
    }
    func login(_ id:String,_ origin:String,path:String="/admin/books") {
        guard let url=URL(string:origin+path) else { failure(id,t("Укажите HTTPS-адрес сайта без пути."));return }
        if origin != loginOrigin || loginWeb == nil {
            closeSitePopups()
            loginWindow?.close()
            let config=WKWebViewConfiguration()
            // Never attach the local filesystem bridge to remote content.
            let store=WKWebsiteDataStore.nonPersistent()
            config.websiteDataStore=store
            let view=WKWebView(frame:.zero,configuration:config)
            view.navigationDelegate=self
            view.uiDelegate=self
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
    let pdfWorker = DispatchQueue(label: "org.bookworkflow.manager.pdftext", qos: .utility)
    let megaWorker = DispatchQueue(label: "org.bookworkflow.manager.mega", qos: .utility)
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
        window.setFrameAutosaveName("BookWorkflowMainWindow")
        window.setFrameUsingName("BookWorkflowMainWindow")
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
        let view=submenu(t("Вид"))
        command(view,"Таблица","table")
        command(view,"Галерея","gallery")
        view.addItem(NSMenuItem.separator())
        command(view,"Показать или скрыть боковую панель","toggle-left")
        command(view,"Показать или скрыть карточку книги","toggle-right")
        let sorting=NSMenu()
        let sortItem=NSMenuItem(title:t("Сортировка"),action:nil,keyEquivalent:"")
        sortItem.submenu=sorting
        view.addItem(sortItem)
        command(sorting,"По названию","sort-title")
        command(sorting,"По автору","sort-author")
        command(sorting,"По категории","sort-category")
        command(sorting,"По готовности","sort-progress")
        command(sorting,"Последние добавленные","sort-created")
        command(sorting,"Последние изменения","sort-recent")
        command(sorting,"По дате готовности","sort-completed")
        let catalog=submenu(t("Каталог"))
        command(catalog,"Обновить каталог","refresh","r")
        command(catalog,"Добавить язык или категорию","hierarchy")
        command(catalog,"Действия с книгами","bulk")
        command(catalog,"Автоисправление","auto-fix")
        command(catalog,"Проверить форматы Word","word-audit")
        command(catalog,"Создать недостающие PDF","create-pdfs")
        command(catalog,"История изменений","history")
        command(catalog,"Статистика файлов","file-stats")
        command(catalog,"Авторы","authors")
        let site=submenu(t("Сайт"))
        command(site,"Синхронизировать с сайтом","sync")
        command(site,"Опубликовать выбранные","publish-selected")
        command(site,"Открыть админ-панель","site-open")
        let settings=submenu(t("Настройки"))
        command(settings,"Мастер настройки","setup")
        command(settings,"Выбрать папку библиотеки","choose","o")
        command(settings,"Интеграции","integrations")
        command(settings,"Резервное копирование MEGA","mega-settings")
        command(settings,"Обязательные форматы","formats")
        command(settings,"Шаблон мокапа","mockup-template")
        command(settings,"Отметка EPUB","epub-branding")
        command(settings,"Язык интерфейса","language")
        command(settings,"Оформление","theme")
        let help=submenu(t("Помощь"))
        command(help,"Репозиторий GitHub","github")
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
        if isSiteView(webView) {
            // A trusted opener may begin with an empty popup and then navigate.
            // Local files, other origins and non-HTTPS destinations remain blocked.
            let isBlank=url?.absoluteString=="about:blank"
            let relatedBlank=isBlank && (loginPopups[ObjectIdentifier(webView)] != nil ||
                (navigationAction.targetFrame==nil && allowedSiteURL(navigationAction.sourceFrame.request.url)))
            decisionHandler(allowedSiteURL(url) || relatedBlank ? .allow : .cancel)
            return
        }
        let bundled = Bundle.main.url(forResource: "index-"+language, withExtension: "html")
        decisionHandler(url?.isFileURL == true && url?.standardizedFileURL == bundled?.standardizedFileURL ? .allow : .cancel)
    }
    func webView(_ webView:WKWebView, createWebViewWith configuration:WKWebViewConfiguration,
                 for navigationAction:WKNavigationAction, windowFeatures:WKWindowFeatures) -> WKWebView? {
        // Next.js links and window.open can request a new browsing context.
        // Use WebKit's supplied related configuration so the login is retained.
        guard isSiteView(webView),navigationAction.targetFrame==nil,
              allowedSiteURL(navigationAction.sourceFrame.request.url),
              allowedSiteURL(navigationAction.request.url) || navigationAction.request.url?.absoluteString=="about:blank"
        else { return nil }
        let popup=WKWebView(frame:.zero,configuration:configuration)
        popup.navigationDelegate=self
        popup.uiDelegate=self
        let panel=NSWindow(contentRect:NSRect(x:0,y:0,width:920,height:660),
                           styleMask:[.titled,.closable,.resizable,.miniaturizable],backing:.buffered,defer:false)
        panel.title=t("Вход на сайт")+" — "+(loginOrigin ?? "")
        panel.isReleasedWhenClosed=false
        panel.contentView=popup
        panel.delegate=self
        panel.center()
        loginPopups[ObjectIdentifier(popup)]=panel
        panel.makeKeyAndOrderFront(nil)
        return popup
    }
    func webViewDidClose(_ webView:WKWebView) {
        if let panel=loginPopups[ObjectIdentifier(webView)] {
            panel.close()
        } else if webView === loginWeb {
            loginWindow?.orderOut(nil)
        }
    }
    private func siteDialogWindow(_ view:WKWebView,_ frame:WKFrameInfo) -> NSWindow? {
        guard isSiteView(view),allowedSiteURL(frame.request.url),let panel=view.window,panel.isVisible else {return nil}
        return panel
    }
    private func siteAlert(_ message:String) -> NSAlert {
        let alert=NSAlert()
        alert.messageText=t("Сообщение сайта")
        alert.informativeText=message
        return alert
    }
    func webView(_ webView:WKWebView,runJavaScriptAlertPanelWithMessage message:String,
                 initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping ()->Void) {
        guard let panel=siteDialogWindow(webView,frame) else {completionHandler();return}
        let alert=siteAlert(message)
        alert.addButton(withTitle:t("Закрыть"))
        alert.beginSheetModal(for:panel) { _ in completionHandler() }
    }
    func webView(_ webView:WKWebView,runJavaScriptConfirmPanelWithMessage message:String,
                 initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping (Bool)->Void) {
        guard let panel=siteDialogWindow(webView,frame) else {completionHandler(false);return}
        let alert=siteAlert(message)
        alert.addButton(withTitle:t("Подтвердить"))
        alert.addButton(withTitle:t("Отмена"))
        alert.beginSheetModal(for:panel) { response in completionHandler(response == .alertFirstButtonReturn) }
    }
    func webView(_ webView:WKWebView,runJavaScriptTextInputPanelWithPrompt prompt:String,defaultText:String?,
                 initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping (String?)->Void) {
        guard let panel=siteDialogWindow(webView,frame) else {completionHandler(nil);return}
        let alert=siteAlert(prompt)
        let field=NSTextField(frame:NSRect(x:0,y:0,width:320,height:24))
        field.stringValue=defaultText ?? ""
        alert.accessoryView=field
        alert.addButton(withTitle:t("Подтвердить"))
        alert.addButton(withTitle:t("Отмена"))
        alert.window.initialFirstResponder=field
        alert.beginSheetModal(for:panel) { response in completionHandler(response == .alertFirstButtonReturn ? field.stringValue : nil) }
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
        environment["BWM_PDF_VALIDATOR"] = Bundle.main.resourceURL?.appendingPathComponent("BWMNativeHelper").path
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
        if ["api_sync","publish_run","publish_batch","publish_prepare_batch","mega_run"].contains(body["action"] as? String ?? "") {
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
        let action = body["action"] as? String ?? ""
        let queue = action == "pdf_text_check" ? pdfWorker : ["mega_run","mega_restore","mega_connect","mega_probe","mega_restart"].contains(action) ? megaWorker : worker
        queue.async {
            do {
                var enriched = body
                enriched["uiLanguage"] = self.language
                if ["api_sync","publish_run","publish_batch","publish_prepare_batch","mega_run"].contains(body["action"] as? String ?? "") { enriched["emitProgress"]=true }
                let response = try self.backend(enriched) { event in
                    DispatchQueue.main.async { self.respondProgress(id,event) }
                }
                DispatchQueue.main.async {
                    var result = response
                    if let pdfPath=result.removeValue(forKey:"pdfPath") as? String {
                        result["pages"]=PDFDocument(url:URL(fileURLWithPath:pdfPath))?.pageCount ?? 0
                    }
                    if var items=result["items"] as? [[String:Any]], body["action"] as? String == "publish_prepare_batch" {
                        for i in items.indices {
                            if let path=items[i].removeValue(forKey:"pdfPath") as? String {
                                items[i]["pages"]=PDFDocument(url:URL(fileURLWithPath:path))?.pageCount ?? 0
                            }
                        }
                        result["items"]=items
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
            closeSitePopups()
            loginWindow?.close();loginWindow=nil;loginWeb=nil;loginStore=nil;loginOrigin=nil
            respond(id,["ok":true])
        case "site_authors":
            guard let origin=loginOrigin,loginStore != nil else {failure(id,t("Войдите в админ-панель сайта."));return}
            login(id,origin,path:"/admin/authors")
        case "site_authors_browser":
            guard let origin=loginOrigin,let url=URL(string:origin+"/admin/authors") else {failure(id,t("Войдите в админ-панель сайта."));return}
            // The browser has its own session. Never export the application's cookies.
            if NSWorkspace.shared.open(url) {respond(id,["ok":true])}
            else {failure(id,t("Не удалось открыть сайт в браузере."))}
        case "api_sync","publish_prepare","publish_run","publish_prepare_batch","publish_batch","publish_authors":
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
        case "choose_setup_folder":
            let panel=NSOpenPanel()
            panel.title=t("Выберите папку библиотеки")
            panel.canChooseDirectories=true; panel.canChooseFiles=false; panel.allowsMultipleSelection=false
            panel.canCreateDirectories=true
            if panel.runModal() == .OK, let url=panel.url {
                respond(id,["ok":true,"source":url.path])
            } else { respond(id,["ok":true,"cancelled":true]) }
        case "choose_root":
            let panel=NSOpenPanel()
            panel.title=t("Выберите общую папку с папками языков")
            panel.canChooseDirectories=true; panel.canChooseFiles=false; panel.allowsMultipleSelection=false
            if panel.runModal() == .OK, let url=panel.url {
                dispatchBackend(id,["action":"set_root","source":url.path])
            } else { respond(id,["ok":true,"cancelled":true]) }
        case "choose_mockup_template":
            let panel=NSOpenPanel()
            panel.title=t("Выберите PSD-шаблон мокапа")
            panel.canChooseDirectories=false; panel.canChooseFiles=true; panel.allowsMultipleSelection=false
            panel.allowedFileTypes=["psd"]
            if panel.runModal() == .OK, let url=panel.url {
                dispatchBackend(id,["action":"import_mockup_template","source":url.path])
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
        case "mega_download":
            if let url = URL(string:"https://mega.nz/cmd") { NSWorkspace.shared.open(url) }
            respond(id,["ok":true])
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
let delegate = AppDelegate()
let app = NSApplication.shared
app.delegate = delegate
app.run()
#else
// Headless native rendering: ImageIO reads the real cover image, CoreGraphics
// stretches it to the template rectangle and composites the extracted layers.
private struct MockupLayer: Decodable {
    let x:Int, y:Int, width:Int, height:Int
    let png:Data
    func image() -> CGImage? {
        guard let src=CGImageSourceCreateWithData(png as CFData,nil),
              let im=CGImageSourceCreateImageAtIndex(src,0,nil),
              im.width==width, im.height==height else { return nil }
        return im
    }
}
private struct MockupTemplate: Decodable {
    let version:Int, width:Int, height:Int
    let layers:[String:MockupLayer]
    let shadowBlend:String, highlightBlend:String
    let contrast:[[Int]]?
}
private func mockupContext(_ w:Int,_ h:Int) -> CGContext? {
    guard w>0,h>0,w<=2048,h<=2048,w*h<=4000000,
          let color=CGColorSpace(name:CGColorSpace.sRGB) else { return nil }
    return CGContext(data:nil,width:w,height:h,bitsPerComponent:8,bytesPerRow:0,space:color,
                     bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue)
}
private func mockupRect(_ layer:MockupLayer,_ h:Int,_ x:Int=0,_ y:Int=0) -> CGRect {
    return CGRect(x:CGFloat(layer.x-x),y:CGFloat(h-(layer.y-y)-layer.height),
                  width:CGFloat(layer.width),height:CGFloat(layer.height))
}
private struct MockupPlacement: Decodable {
    let mode:String
    let width:Int, height:Int, x:Int, y:Int
    var valid:Bool {
        return ["stretch","fit"].contains(mode) && (50...200).contains(width) && (50...200).contains(height) && (-50...50).contains(x) && (-50...50).contains(y)
    }
    static let standard=MockupPlacement(mode:"stretch",width:100,height:100,x:0,y:0)
}
private func mockupPlacementRect(_ place:MockupPlacement,_ bounds:CGRect,_ image:CGImage) -> CGRect {
    var w=bounds.width,h=bounds.height
    if place.mode=="fit" {
        let ratio=min(w/CGFloat(image.width),h/CGFloat(image.height))
        w=CGFloat(image.width)*ratio;h=CGFloat(image.height)*ratio
    }
    w *= CGFloat(place.width)/100;h *= CGFloat(place.height)/100
    let x=bounds.midX-w/2+bounds.width*CGFloat(place.x)/100
    let y=bounds.midY-h/2-bounds.height*CGFloat(place.y)/100
    return CGRect(x:x,y:y,width:w,height:h)
}
private func renderBookMockup(_ templatePath:String,_ coverPath:String,_ outputPath:String,_ placement:MockupPlacement = .standard) -> Bool {
    guard let data=try? Data(contentsOf:URL(fileURLWithPath:templatePath)),
          data.count<=32*1024*1024,
          let spec=try? JSONDecoder().decode(MockupTemplate.self,from:data),spec.version==1,
          let bg=spec.layers["background"],let shadow=spec.layers["shadow"],
          let cover=spec.layers["cover"],let highlight=spec.layers["highlights"],
          let backgroundImage=bg.image(),let shadowImage=shadow.image(),
          let mask=cover.image(),let highlightImage=highlight.image(),
          let canvas=mockupContext(spec.width,spec.height),
          let front=mockupContext(cover.width,cover.height),
          cover.x>=0,cover.y>=0,cover.x+cover.width<=spec.width,cover.y+cover.height<=spec.height,
          let source=CGImageSourceCreateWithURL(URL(fileURLWithPath:coverPath) as CFURL,nil),
          let coverImage=CGImageSourceCreateThumbnailAtIndex(source,0,[
                kCGImageSourceCreateThumbnailFromImageAlways as String:true,
                kCGImageSourceCreateThumbnailWithTransform as String:true,
                kCGImageSourceThumbnailMaxPixelSize as String:4096
          ] as [String:Any] as CFDictionary) else { return false }
    let full=CGRect(x:0,y:0,width:CGFloat(spec.width),height:CGFloat(spec.height))
    let coverRect=CGRect(x:0,y:0,width:CGFloat(cover.width),height:CGFloat(cover.height))
    canvas.setFillColor(red:1,green:1,blue:1,alpha:1);canvas.fill(full)
    canvas.interpolationQuality = .high
    canvas.draw(backgroundImage,in:mockupRect(bg,spec.height))
    canvas.setBlendMode(spec.shadowBlend=="lbrn" ? .plusDarker : (spec.shadowBlend=="mul" ? .multiply : .normal))
    canvas.draw(shadowImage,in:mockupRect(shadow,spec.height))
    canvas.setBlendMode(.normal)
    front.interpolationQuality = .high
    front.setFillColor(red:1,green:1,blue:1,alpha:1);front.fill(coverRect)
    // Independent width and height scaling exactly follows the original workflow.
    front.draw(coverImage,in:mockupPlacementRect(placement,coverRect,coverImage))
    front.setBlendMode(spec.highlightBlend=="scrn" ? .screen : .normal)
    front.draw(highlightImage,in:mockupRect(highlight,cover.height,cover.x,cover.y))
    front.setBlendMode(.destinationIn)
    front.draw(mask,in:coverRect)
    guard let face=front.makeImage() else {return false}
    canvas.draw(face,in:mockupRect(cover,spec.height))
    // Apply the compatible master RGB contrast curve after compositing.
    if let points=spec.contrast,points.count>=2,points.count<=32,
       points.allSatisfy({$0.count==2 && $0.allSatisfy({(0...255).contains($0)})}),
       points.first==[0,0],points.last==[255,255],
       zip(points,points.dropFirst()).allSatisfy({$0.0[0]<$0.1[0]}),
       let buffer=canvas.data {
        var lut=[UInt8](repeating:0,count:256)
        var j=0
        for v in 0...255 {
            while j+1<points.count-1 && v>points[j+1][0] {j+=1}
            let a=points[j],b=points[j+1]
            let fraction=Double(v-a[0])/Double(b[0]-a[0])
            let mapped=Double(a[1])+fraction*Double(b[1]-a[1])
            lut[v]=UInt8(max(0,min(255,Int(mapped.rounded()))))
        }
        let pixels=buffer.bindMemory(to:UInt8.self,capacity:canvas.bytesPerRow*spec.height)
        for row in 0..<spec.height {
            for col in 0..<spec.width {
                let i=row*canvas.bytesPerRow+col*4
                pixels[i]=lut[Int(pixels[i])];pixels[i+1]=lut[Int(pixels[i+1])];pixels[i+2]=lut[Int(pixels[i+2])]
            }
        }
    }
    guard let output=canvas.makeImage(),
          let dest=CGImageDestinationCreateWithURL(URL(fileURLWithPath:outputPath) as CFURL,"public.png" as CFString,1,nil) else {return false}
    CGImageDestinationAddImage(dest,output,nil)
    return CGImageDestinationFinalize(dest)
}
if CommandLine.arguments.count >= 5 && CommandLine.arguments[1] == "--render-mockup" {
    var placement=MockupPlacement.standard
    if CommandLine.arguments.count == 6 {
        guard let value=try? JSONDecoder().decode(MockupPlacement.self,from:Data(CommandLine.arguments[5].utf8)),value.valid else {exit(1)}
        placement=value
    } else if CommandLine.arguments.count != 5 {exit(1)}
    exit(renderBookMockup(CommandLine.arguments[2],CommandLine.arguments[3],CommandLine.arguments[4],placement) ? 0 : 1)
}

// Non-GUI mode for validating an exported PDF before it enters the library.
if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--validate-pdf" {
    if let pdf = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[2])),
       !pdf.isLocked, pdf.pageCount > 0, pdf.page(at: 0) != nil, pdf.page(at: pdf.pageCount - 1) != nil {
        exit(0)
    }
    exit(1)
}
// Extract local text only, not page images or OCR. Ignore isolated page
// numbers and replacement glyphs so scanned pages are not marked readable.
if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--check-pdf-text" {
    var result: [String: Any] = ["status":"unverified","pages":0,"textPages":0]
    if let pdf = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[2])) {
        let total = pdf.pageCount
        if pdf.isLocked || !pdf.allowsCopying {
            result = ["status":"restricted","pages":total,"textPages":0]
        } else if total > 0 {
            var readable = 0, failed = false
            for index in 0..<total {
                autoreleasepool {
                    guard let page = pdf.page(at:index) else { failed = true; return }
                    if let string = page.string {
                        var letters = 0
                        for scalar in string.unicodeScalars {
                            if CharacterSet.letters.contains(scalar) { letters += 1 }
                            if letters >= 20 { readable += 1; break }
                        }
                    }
                }
            }
            result = ["status":failed ? "unverified" : "ok","pages":total,"textPages":readable]
        }
    }
    if let bytes = try? JSONSerialization.data(withJSONObject:result), let json = String(data:bytes,encoding:.utf8) { print(json); exit(0) }
    exit(1)
}

exit(2)
#endif
