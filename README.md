# EVmate pro Home Assistant

Integrace komunikuje přímo s **EVmate SmartModul** nebo **IoTMeter** přes lokální HTTP API. V Home Assistantu vyber **Nastavení → Zařízení a služby → Přidat integraci → EVmate**, zadej IP adresu nebo název hostitele a port (výchozí `8000`). Adresu lze později změnit volbou **Překonfigurovat**.

## Instalace

- **HACS.** V HACS přidej vlastní repozitář `https://github.com/paveto/ev-mate-ha` v kategorii **Integrace**, stáhni **EVmate** a restartuj Home Assistant.
- **Ručně.** Zkopíruj adresář `custom_components/evmate` do složky `custom_components` svého Home Assistantu a restartuj Home Assistant.

## Co integrace poskytuje

| Zařízení | Měření | Ovládání |
| --- | --- | --- |
| SmartModul | Nabíjecí výkon a energie, stav konektoru, případně proud, energie a doba relace podle firmwaru | Nastavení nabíjecího proudu od 6 A do limitu načteného z modulu, nejvýše 32 A, a povolení nabíjecí relace v režimu autorizace RFID |
| IoTMeter | Výkon a import/export na elektroměru, stavy připojených konektorů | Čtení přes tuto integraci, regulaci obstarává IoTMeter |

Fázové senzory lze zapnout v seznamu entit zařízení. Nabíjecí výkon a kumulovanou energii ze SmartModulu lze vybrat pro **jednotlivá zařízení** v nastavení panelu **Energie**, pokud měří větev wallboxu. Příkon a energie hlavního IoTMeteru jsou měření hlavního elektroměru.

Ovládání na SmartModulu vyžaduje, aby firmware poskytoval `EVSE_CURRENT`, maximální povolený proud a povoloval externí regulaci, pokud ji firmware oznamuje. Integrace při připojení a pravidelném čtení nic nezapisuje. Nastavenou hodnotu po změně znovu přečte ze zařízení.

### Zapnutí a vypnutí nabíjení

Přepínač **Povolení nabíjení** autorizuje nebo zastaví relaci přes dočasnou hodnotu `RFID_VERIFY`. SmartModul musí tuto hodnotu poskytovat, mít v aplikaci IoTMeter povolený režim **RFID autorizace**. Integrace tato trvalá nastavení nemění. Tímto přepínačem povolíš nabíjení, pokud je auto připojené a nabíjení umožní vlastní pravidla zařízení i vozidla. Případná externí regulace přes RS485 má dál vlastní vliv na skutečné nabíjení. Stav skutečného odběru ukazuje samostatná entita **Auto se nabíjí**.

Pro automatizace jsou dostupné také entity **Auto připojeno**, **Režim autorizace RFID**, **Externí regulace**, **Vzdálené povolení dostupné** a podle firmwaru **Chyba komunikace wallboxu**.

[Dokumentace místního API SmartModul](https://www.evracing.cz/user/documents/upload/Smartmodul_json.pdf) · [Původní projekt IoTMeter pro Home Assistant](https://github.com/vit-evmate/iotmeter-homeassistant)
