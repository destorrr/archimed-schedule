# Модель локальной базы данных

Предварительная схема, не готовая миграция. Идентификаторы МИС сохраняются; локальные сущности имеют собственные ключи. Разделение импортированных и локальных таблиц обязательно.

| Таблица | Назначение и ключевые связи |
|---|---|
| mis_buildings | source_id, name, active |
| mis_rooms | source_id, building_id, number, name, active |
| mis_doctors | source_id, fullname, primary_specialty_id, is_reception, active |
| mis_specialties | source_id, name, active |
| mis_doctor_specialties | doctor_id, specialty_id, primary/active |
| mis_schedules | source_id, doctor_id, room_id, shift_date, start_minute, end_minute, day_type; минимально необходимые признаки отсутствия после проверки |
| organizations | id, name, active |
| organization_buildings | organization_id, building_id; UNIQUE building_id |
| users | id, login unique, password_hash, role, active |
| user_organizations | user_id, organization_id; UNIQUE user_id для ответственного |
| building_settings | building_id, public_name |
| room_settings | room_id, public_name |
| doctor_settings | doctor_id, необязательный organization_id, публичное описание, учёная степень; уникальность общего и организационного уровня |
| displays | id, organization_id, slug unique, name, enabled, mode |
| display_buildings / display_rooms | выбранные корпуса и кабинеты; принадлежность организации проверяется на сервере |
| display_doctors | правила включения/исключения и ручной порядок |
| display_settings | индивидуальные параметры и ссылка на шаблон |
| display_templates | многоразовые параметры оформления |
| display_heartbeats | display_id, last_seen, история с ограничением срока |
| sync_runs | тип запуска, начало/конец, результат, счётчики, безопасная ошибка |
| system_settings | интервалы, сроки хранения и несекретные параметры |
| audit_log | субъект, организация, действие, объект, дата, безопасные изменения |

Не хранить сведения о пациентах, секреты МИС и произвольные внутренние поля. Локальные настройки не каскадно удаляются при исчезновении объекта из МИС. Индексы по датам смен, связям и slug; ограничения уникальности и принадлежности. Снимок и время успешной синхронизации фиксировать одной транзакцией. Отдельно учитывать состояние справочников и смен. Детали полей, схемы наследования, хранения логотипов и индексы уточнить в миграциях.
