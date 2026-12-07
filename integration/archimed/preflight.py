"""Owner-invoked read-only checks. Never import into PostgreSQL or print source rows."""
import argparse
import logging
from integration.archimed.connection import MisConnection, MisConnectionError, MisTlsModeError, warn_tls_mode
from integration.archimed.source import ArchimedSource,clinic_today,window,validate
from integration.archimed.directories import ArchimedDirectories,normalize

def check(connect):
    start,end=window(clinic_today())
    directories=normalize(ArchimedDirectories(connect).fetch())
    shifts=ArchimedSource(connect).fetch(start,end)
    validate(shifts,start,end)
    doctors={x["source_id"] for x in directories[3] if x["active"]}
    buildings={x["source_id"] for x in directories[0] if x["active"]}
    rooms={x["source_id"] for x in directories[1] if x["active"] and x["building_id"] in buildings}
    if not buildings or not rooms or not doctors:
        raise ValueError("Справочники пусты")
    if any(s.doctor_id not in doctors or s.room_id not in rooms for s in shifts):
        raise ValueError("Не разрешены ссылки смен")
    return {"buildings":len(buildings),"rooms":len(rooms),"doctors":len(doctors),"shifts":len(shifts)}

def main():
    parser=argparse.ArgumentParser(description="Предварительная проверка МИС без импорта")
    parser.add_argument("--confirm-read-only",action="store_true",required=True)
    parser.parse_args()
    try:
        config=MisConnection.from_env()
        logging.basicConfig(level=logging.INFO,format="%(levelname)s %(message)s")
        warn_tls_mode(config.tls_mode)
        counts=check(config.connect)
    except (MisConnectionError,MisTlsModeError) as exc:
        print("Проверка МИС не пройдена. "+str(exc))
        return 1
    except Exception:
        print("Проверка МИС не пройдена. Проверьте драйвер, MIS_TLS_MODE, права SELECT и параметры подключения.")
        return 1
    print("Корпусов: {buildings}; кабинетов: {rooms}; врачей: {doctors}; смен: {shifts}".format(**counts))
    print("Проверка чтения пройдена. Данные не импортированы. Требуется сверка с МИС и проверка прав DBA.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
