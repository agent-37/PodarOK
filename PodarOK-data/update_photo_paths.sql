BEGIN;
SET LOCAL client_encoding = 'UTF8';
SET LOCAL lock_timeout = '10s';

WITH folders(old_folder, new_folder) AS (
    VALUES
        ('1 сентября',           'gift-001'),
        ('8 марта',              'gift-002'),
        ('14 февраля',           'gift-003'),
        ('23 февраля',           'gift-004'),
        ('Выпускной',            'gift-005'),
        ('Годовщина',            'gift-006'),
        ('День матери или отца', 'gift-007'),
        ('День Рождения',        'gift-008'),
        ('Новоселье',            'gift-009'),
        ('Новый год',            'gift-010'),
        ('Особенный день',       'gift-011'),
        ('Пасха',                'gift-012'),
        ('Рождение ребенка',     'gift-013'),
        ('Рождество',            'gift-014'),
        ('Свадьба',              'gift-015')
), paths AS (
    SELECT photo.id,
           '/img/photos/' || folders.new_folder || '/' ||
           substr(photo.photo_url, length('./' || folders.old_folder || '/') + 1) ||
           '.png' AS new_url
    FROM public.gift_photo AS photo
    JOIN folders ON starts_with(photo.photo_url, './' || folders.old_folder || '/')
)
UPDATE public.gift_photo AS photo
SET photo_url = paths.new_url
FROM paths
WHERE photo.id = paths.id;


DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM public.gift_photo WHERE starts_with(photo_url, './')) THEN
        RAISE EXCEPTION 'Unmapped relative photo paths found. No changes saved.';
    END IF;
END $$;

SELECT count(*) AS total_photos,
       count(*) FILTER (
           WHERE photo_url ~ '^/img/photos/gift-[0-9]{3}/[^/]+\.png$'
       ) AS ready_photos
FROM public.gift_photo;

COMMIT;
