# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

AGENTS.md, imported above, is the source of truth for working rules, the code map, setup, and run commands. This file adds test and lint commands plus cross-file behavior that is easy to miss. The repository is a fork of the reliableengineer.club engine; the README asks forks to keep their own behavior behind flags in `club/features.py` so upstream fixes keep merging cleanly.

## Tests and lint

Backend tests use Django's test runner and need reachable PostgreSQL and Redis (an unpatched `async_task` call enqueues to Redis). `TESTS_RUN` turns off the Vite dev server, so tests that render pages read the compiled manifest: build the frontend once per checkout before running them.

```sh
npm run build --prefix frontend
TESTS_RUN=true uv run python manage.py test                  # full suite, same as make test
TESTS_RUN=true uv run python manage.py test posts            # one app
TESTS_RUN=true uv run python manage.py test posts.tests.test_views.TestPostViews.test_show_post
TESTS_RUN=true uv run python manage.py test posts --keepdb   # reuse the test database between runs
docker compose exec -e TESTS_RUN=true club_app python3 manage.py test posts

npm test --prefix frontend                                   # Vitest + jsdom, frontend/src/__tests__/*.test.js
npm test --prefix frontend -- Toggle                         # only test files matching "Toggle"

uv run flake8 posts/views/posts.py                           # changed files; make lint runs the whole repo
```

- Any non-empty `TESTS_RUN` enables test mode. Django forces `DEBUG=False` during tests, so test-only behavior checks `settings.TESTS_RUN` instead, such as the `debug/me.json` route in `club/urls.py`.
- CI (`.github/workflows/tests.yml`) blocks only on flake8 `E9,F63,F7,F82` and prints everything else as warnings, so check changed files yourself against `setup.cfg`.
- In PowerShell, set `$env:TESTS_RUN = "true"` before the command. The Makefile requires bash.
- Tests are Django `TestCase` classes in `<app>/tests/test_*.py` (plus `ai/tests.py`). Shared helpers: `create_approved_user()` and `login()` in `debug/utils_for_tests.py`, `HelperClient` in `debug/helpers.py`. Patch queued work where it is imported, for example `patch("bot.handlers.moderation.async_task")`.

## Architecture that spans files

### Requests, auth, and errors

- `club.middleware.me` sets `request.me` and `request.my_session` from the `token` cookie or `?token=`. Sessions are cached in Redis for 3 minutes (`authn/cache.py`); code that revokes sessions clears that cache with `clear_auth_token_cache()` or `clear_auth_token_cache_for_user()`.
- `require_auth` redirects to the URL whose name equals the reason from `authn.helpers.get_access_denied_reason()` (`banned`, `membership_expired`, `intro`, `rejected`, `on_review`), so those URL names are load-bearing. Paths under `/profile/`, `/auth/`, and `/intro/` still need a session but skip the membership and moderation checks.
- `@api(require_auth=..., scopes=...)` also accepts an `X-Service-Token` header or `service_token` parameter (the app owner becomes `request.me`) and OAuth Bearer tokens, because the club is its own OpenID/OAuth2 provider (`authn/providers/openid.py`, `authn/views/openid.py`). An API view returns a dict or a response; `ClubException`s are rewrapped as `ApiException`, and unexpected errors are logged and returned with the exception class name as the code.
- Page views raise `club.exceptions` classes. `club.middleware.ExceptionMiddleware` renders `error.html` with status 400, or the JSON `{"error": {...}}` shape for `ApiException`.

### Members

- `User.moderation_status` moves `intro` → `on_review` (`users/views/intro.py`) → `approved` or `rejected`. Approval and its side effects (intro publication, search index, notification, chat announcement) exist only in the club bot's moderator buttons (`bot/handlers/moderation.py`); editing the field in Godmode skips them. Godmode's `unmoderate` action rejects.
- Access also requires a future `membership_expires_at`. Membership is free: `join` in `authn/views/auth.py` creates intro-status members with a 100-year date, and Godmode's prolong action (`users.helpers.extend_membership`) restores expired members. The `payments` and `invites` apps now only keep their models and tables as history; only `tickets` still takes Stripe payments.
- `User.roles` holds `curator`, `moderator`, and `god`; `is_moderator` and `is_curator` are also true for gods.

### Posts and comments

- `Post.TYPES` drives the type-filtered feed URL patterns in `club/urls.py`, the compose forms in `POST_TYPE_MAP` (`posts/forms/compose.py`), and the templates in `templates/posts/{show,items,compose}/<type>.html` (show falls back to `post.html`). A new type touches all of them.
- Lifecycle: draft → `Post.publish()` makes it `link_only` with moderation `pending` → approval makes it `everywhere`. `Post.delete()` is a soft delete (draft plus `deleted_at`), and `clear()` replaces the text and reassigns the post to the `deleted` user.
- `Post.visible_objects()`, `visible_objects_for_user()`, and `objects_for_user()` only filter drafts and link-only posts. `posts/views/feed.py` shows the mute, anonymous `is_public`, and room-only filters that callers add on top.
- Post moderation runs in two places with matching side effects: `godmode/actions/post_moderate.py` on the web and `bot/handlers/moderation.py` from Telegram. Change both together; rejection reasons are shared from `posts/moderation.py` and `users/moderation.py`.
- `Post.html` and `Comment.html` cache rendered Markdown, filled lazily by the `render_post` tag (`posts/templatetags/posts.py`) and `comments/templatetags/comments.py`. Set `html = None` whenever text changes. With `DEBUG` on, both re-render on every view, which hides a missed reset locally; weekly digests never re-render.

### Side effects are explicit

The code registers no Django signal receivers, so none of the side effects listed in AGENTS.md happen automatically. Each write path calls `SearchIndex.update_post_index()`, `update_comment_index()`, or `update_user_index()` (PostgreSQL full-text search in `search/models.py`) and `async_task(...)` with senders from `notifications/telegram/` and `notifications/email/` itself. A new write path should copy the follow-ups of its siblings across views, Godmode actions, bot handlers, and commands; `rebuild_search_index` repairs the index.

### Godmode

- `godmode/config.py` declares the whole admin as one `ADMIN = ClubAdmin(groups=[...])` tree of `ClubAdminModel` and `ClubAdminPage` entries; the dataclasses in `godmode/admin.py` build each `ModelForm` from `edit_fields`, `hide_fields`, and `widgets`. By default moderators and gods list and edit, and only gods create and delete.
- Generic edits save with a plain `form.save()` and skip notifications, `SearchIndex`, and `html` resets. Override `save_model()` as `PostAdminModel` (`godmode/post_admin.py`) does, or put state transitions in a `ClubAdminAction(get=..., post=...)` from `godmode/actions/`.
- `godmode.models.ClubSettings` holds cached runtime key/value settings edited in Godmode. Code-level toggles live in `club/features.py` and are applied with `feature_switch` or `require_feature` from `common/feature_flags.py`.

### Frontend islands

- `{% react "Name" ... %}` emits a `data-island` element, and `frontend/src/core/islands.js` lazy-loads `frontend/src/components/Name.jsx` through `import.meta.glob`, so the file name is the island name. Plain markup can mount an island with `data-island` plus `data-prop-*` or `data-json-*` attributes; the element's text becomes the `label` prop when none is given.
- Islands mount once on page load (`frontend/src/main.js`); markup inserted later needs `mountIslands(root)`.
- `frontend/src/App.js` holds the non-React page behavior: navigation, image zoom, EasyMDE setup, and comment-thread state. `ClubApi` (`frontend/src/lib/api.service.js`) sends cookie-authenticated requests and throws the API's `error.message` or `error.title`.
- `templates/common/js.html` and `templates/common/css.html` load the Vite entries.

## Local environment

- `DEBUG` is on unless `DEBUG=false`. In debug mode `/godmode/dev_login/` signs in as the `dev` account (created with the `god` role) and `/godmode/random_login/` creates a new member.
- python-dotenv loads only the first `.env` found walking up from `club/`, so a leftover `club/.env` silently replaces the root `.env`. Exported variables win over both.
- `import_posts_to_dev` downloads posts from the live reliableengineer.club, which counts as connecting to production. Do not run it unless the user explicitly asks.
