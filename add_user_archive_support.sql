-- Run in the Supabase SQL editor before using user archiving.
ALTER TABLE public.profiles
ADD COLUMN IF NOT EXISTS archived_at TIMESTAMPTZ;

COMMENT ON COLUMN public.profiles.archived_at IS
  'When set, the profile is archived and the user cannot access the application.';
