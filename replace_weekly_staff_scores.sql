-- Apply before deploying the weekly recognition score replacement workflow.
-- Replaces one entire week's recognition and scores atomically.
CREATE OR REPLACE FUNCTION public.replace_weekly_staff_scores(
    p_week_ending_date date,
    p_scores jsonb,
    p_recognition jsonb
)
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    inserted_count integer;
BEGIN
    IF p_week_ending_date IS NULL OR p_scores IS NULL
       OR jsonb_typeof(p_scores) <> 'array' OR jsonb_array_length(p_scores) = 0
       OR p_recognition IS NULL OR jsonb_typeof(p_recognition) <> 'object' THEN
        RAISE EXCEPTION 'A week, recognition, and at least one score are required';
    END IF;

    PERFORM pg_advisory_xact_lock(hashtext('weekly_staff_scores'), p_week_ending_date - DATE '2000-01-01');

    DELETE FROM public.staff_recognition_scores
    WHERE week_ending_date = p_week_ending_date;

    INSERT INTO public.staff_recognition_scores (
        week_ending_date, staff_member_name, staff_member_id, category_type,
        category_name, score, reasoning, created_by, created_at
    )
    SELECT p_week_ending_date, entry.staff_member_name, entry.staff_member_id,
           entry.category_type, entry.category_name, entry.score, entry.reasoning,
           entry.created_by, entry.created_at
    FROM jsonb_to_recordset(p_scores) AS entry(
        staff_member_name text, staff_member_id uuid, category_type text,
        category_name text, score integer, reasoning text, created_by uuid,
        created_at timestamptz
    );
    GET DIAGNOSTICS inserted_count = ROW_COUNT;

    DELETE FROM public.saved_staff_recognition
    WHERE week_ending_date = p_week_ending_date;

    INSERT INTO public.saved_staff_recognition (
        week_ending_date, ascend_recognition, north_recognition,
        recognition_text, created_by, updated_at
    )
    VALUES (
        p_week_ending_date,
        CASE WHEN p_recognition->>'ascend_recognition' IS NOT NULL
             THEN (p_recognition->>'ascend_recognition')::jsonb END,
        CASE WHEN p_recognition->>'north_recognition' IS NOT NULL
             THEN (p_recognition->>'north_recognition')::jsonb END,
        p_recognition->>'recognition_text',
        (p_recognition->>'created_by')::uuid,
        (p_recognition->>'updated_at')::timestamptz
    );
    RETURN inserted_count;
END;
$$;

REVOKE ALL ON FUNCTION public.replace_weekly_staff_scores(date, jsonb, jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.replace_weekly_staff_scores(date, jsonb, jsonb) TO service_role;
