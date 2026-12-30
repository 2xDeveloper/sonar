"""Every place Sonar looks for a username, and how to read each one."""
import re

from helpers import dig, num, plain, short_date


class Site:
    """One place to look for a username. {u} stands for the name.

    page   the profile a person would open
    check  what Sonar asks instead, when the site has a public API
    must   text that has to be in the answer when the account exists
    gone   text that means the account does not exist
    post   the body, for APIs that want a POST
    read   turns the answer into a profile; without it, the page's own preview tags are used
    """

    def __init__(self, kind, name, page, check=None, must=None, gone=None, post=None, read=None):
        self.kind, self.name, self.page, self.check = kind, name, page, check or page
        self.must, self.gone, self.post, self.read = must, gone, post, read


def profile(name="", bio="", pic="", **facts):
    """What the page shows for one account. Empty facts are left out."""
    return {
        "name": plain(name), "bio": plain(bio), "pic": pic or "",
        "facts": [[k.replace("_", " "), str(v)] for k, v in facts.items() if v not in ("", None, 0, "0")],
    }


def steam(j, text):
    """Steam answers in XML."""
    def x(t):
        m = re.search(rf"<{t}>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{t}>", text, re.S)
        return m.group(1) if m else ""
    return profile(
        x("steamID"), x("summary"), x("avatarFull"), Joined=x("memberSince"), Says_they_live_in=x("location")
    )


def keybase(j, text):
    """Keybase also lists the accounts somebody proved they own."""
    t = dig(j, "them", 0)
    r = profile(
        dig(t, "profile", "full_name"), dig(t, "profile", "bio"), dig(t, "pictures", "primary", "url")
    )
    r["facts"] += [
        ["Proved they own", f"{dig(p, 'nametag')} on {dig(p, 'proof_type')}"]
        for p in dig(t, "proofs_summary", "all", default=[])
    ]
    return r


ALL = [
    # social
    Site(
        "Social", "Bluesky", "https://bsky.app/profile/{u}.bsky.social",
        "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile?actor={u}.bsky.social",
        gone="Profile not found",
        read=lambda j, t: profile(
            dig(j, "displayName"), dig(j, "description"), dig(j, "avatar"),
            Joined=short_date(dig(j, "createdAt")), Followers=num(dig(j, "followersCount")),
            Posts=num(dig(j, "postsCount")),
        ),
    ),
    Site("Social", "Telegram", "https://t.me/{u}", must="tgme_page_title"),
    Site("Social", "YouTube", "https://www.youtube.com/@{u}"),
    Site(
        "Social", "TikTok", "https://www.tiktok.com/@{u}",
        "https://www.tiktok.com/oembed?url=https://www.tiktok.com/@{u}", must="author_name",
        gone='"code":400', read=lambda j, t: profile(dig(j, "author_name"), dig(j, "title")),
    ),
    Site("Social", "Snapchat", "https://www.snapchat.com/add/{u}"),
    Site(
        "Social", "Mastodon", "https://mastodon.social/@{u}",
        "https://mastodon.social/api/v1/accounts/lookup?acct={u}",
        read=lambda j, t: profile(
            dig(j, "display_name"), dig(j, "note"), dig(j, "avatar"), Joined=short_date(dig(j, "created_at")),
            Followers=num(dig(j, "followers_count")), Posts=num(dig(j, "statuses_count")),
        ),
    ),
    Site("Social", "VK", "https://vk.com/{u}"),
    Site("Social", "Tumblr", "https://{u}.tumblr.com/"),
    Site("Social", "Linktree", "https://linktr.ee/{u}"),
    Site(
        "Social", "WordPress", "https://{u}.wordpress.com/",
        "https://public-api.wordpress.com/rest/v1.1/sites/{u}.wordpress.com",
        read=lambda j, t: profile(dig(j, "name"), dig(j, "description"), dig(j, "icon", "img")),
    ),
    Site(
        "Social", "Gravatar", "https://gravatar.com/{u}", "https://gravatar.com/{u}.json",
        read=lambda j, t: profile(
            dig(j, "entry", 0, "displayName"), dig(j, "entry", 0, "aboutMe"),
            dig(j, "entry", 0, "thumbnailUrl"), Says_they_live_in=dig(j, "entry", 0, "currentLocation"),
        ),
    ),
    Site("Social", "About.me", "https://about.me/{u}"),
    Site("Social", "Twitch", "https://www.twitch.tv/{u}", gone="<title>Twitch<"),
    Site(
        "Social", "Kick", "https://kick.com/{u}", "https://kick.com/api/v2/channels/{u}",
        read=lambda j, t: profile(
            dig(j, "user", "username"), dig(j, "user", "bio"), dig(j, "user", "profile_pic"),
            Followers=num(dig(j, "followers_count")),
        ),
    ),
    Site("Social", "Patreon", "https://www.patreon.com/{u}"),
    Site("Social", "Substack", "https://{u}.substack.com/", gone="<title>Substack</title>"),
    Site("Social", "Disqus", "https://disqus.com/by/{u}/"),
    Site(
        "Social", "Wattpad", "https://www.wattpad.com/user/{u}", "https://www.wattpad.com/api/v3/users/{u}",
        gone="User not found",
        read=lambda j, t: profile(
            dig(j, "name"), dig(j, "description"), dig(j, "avatar"), Joined=short_date(dig(j, "createDate")),
            Followers=num(dig(j, "numFollowers")),
        ),
    ),
    Site("Social", "Blogger", "https://{u}.blogspot.com/"),
    Site(
        "Social", "Neocities", "https://neocities.org/site/{u}",
        "https://neocities.org/api/info?sitename={u}", gone="site_not_found",
        read=lambda j, t: profile(
            dig(j, "info", "sitename"), Joined=short_date(dig(j, "info", "created_at")),
            Views=num(dig(j, "info", "views")), Website=dig(j, "info", "domain"),
        ),
    ),
    # code
    Site(
        "Code", "GitHub", "https://github.com/{u}", "https://api.github.com/users/{u}",
        read=lambda j, t: profile(
            dig(j, "name"), dig(j, "bio"), dig(j, "avatar_url"), Joined=short_date(dig(j, "created_at")),
            Followers=num(dig(j, "followers")), Projects=num(dig(j, "public_repos")),
            Company=dig(j, "company"), Website=dig(j, "blog"), Says_they_live_in=dig(j, "location"),
        ),
    ),
    Site(
        "Code", "GitLab", "https://gitlab.com/{u}", "https://gitlab.com/api/v4/users?username={u}",
        must='"username"', read=lambda j, t: profile(dig(j, 0, "name"), "", dig(j, 0, "avatar_url")),
    ),
    Site(
        "Code", "Codeberg", "https://codeberg.org/{u}", "https://codeberg.org/api/v1/users/{u}",
        read=lambda j, t: profile(
            dig(j, "full_name"), dig(j, "description"), dig(j, "avatar_url"),
            Joined=short_date(dig(j, "created")),
        ),
    ),
    Site("Code", "SourceForge", "https://sourceforge.net/u/{u}/profile/"),
    Site(
        "Code", "Launchpad", "https://launchpad.net/~{u}", "https://api.launchpad.net/1.0/~{u}",
        read=lambda j, t: profile(
            dig(j, "display_name"), dig(j, "description"), Joined=short_date(dig(j, "date_created"))
        ),
    ),
    Site(
        "Code", "DEV", "https://dev.to/{u}", "https://dev.to/api/users/by_username?url={u}",
        read=lambda j, t: profile(
            dig(j, "name"), dig(j, "summary"), dig(j, "profile_image"), Joined=dig(j, "joined_at"),
            Says_they_live_in=dig(j, "location"),
        ),
    ),
    Site(
        "Code", "Hacker News", "https://news.ycombinator.com/user?id={u}",
        "https://hacker-news.firebaseio.com/v0/user/{u}.json", must='"id"',
        read=lambda j, t: profile(
            dig(j, "id"), dig(j, "about"), Joined=short_date(dig(j, "created")), Karma=num(dig(j, "karma"))
        ),
    ),
    Site(
        "Code", "Docker Hub", "https://hub.docker.com/u/{u}", "https://hub.docker.com/v2/users/{u}",
        read=lambda j, t: profile(
            dig(j, "full_name"), Joined=short_date(dig(j, "date_joined")), Company=dig(j, "company"),
            Says_they_live_in=dig(j, "location"),
        ),
    ),
    Site(
        "Code", "npm", "https://www.npmjs.com/~{u}",
        "https://registry.npmjs.org/-/v1/search?text=maintainer:{u}&size=1", must='"package"',
        read=lambda j, t: profile(Packages=num(dig(j, "total"))),
    ),
    Site("Code", "RubyGems", "https://rubygems.org/profiles/{u}"),
    Site(
        "Code", "crates.io", "https://crates.io/users/{u}", "https://crates.io/api/v1/users/{u}",
        read=lambda j, t: profile(dig(j, "user", "name"), "", dig(j, "user", "avatar")),
    ),
    Site(
        "Code", "Hugging Face", "https://huggingface.co/{u}", "https://huggingface.co/api/users/{u}/overview",
        read=lambda j, t: profile(
            dig(j, "fullname"), "", dig(j, "avatarUrl"), Models=num(dig(j, "numModels")),
            Followers=num(dig(j, "numFollowers")),
        ),
    ),
    Site(
        "Code", "Codeforces", "https://codeforces.com/profile/{u}",
        "https://codeforces.com/api/user.info?handles={u}", gone="not found",
        read=lambda j, t: profile(
            f'{dig(j, "result", 0, "firstName")} {dig(j, "result", 0, "lastName")}', "",
            dig(j, "result", 0, "titlePhoto"), Rank=dig(j, "result", 0, "rank"),
            Joined=short_date(dig(j, "result", 0, "registrationTimeSeconds")),
        ),
    ),
    Site(
        "Code", "Codewars", "https://www.codewars.com/users/{u}", "https://www.codewars.com/api/v1/users/{u}",
        read=lambda j, t: profile(
            dig(j, "name"), Rank=dig(j, "ranks", "overall", "name"),
            Solved=num(dig(j, "codeChallenges", "totalCompleted")),
        ),
    ),
    Site(
        "Code", "LeetCode", "https://leetcode.com/u/{u}/", "https://leetcode.com/graphql",
        post='{"query":"query{matchedUser(username:\\"{u}\\")'
        '{username profile{realName aboutMe userAvatar ranking}}}"}',
        must='"ranking"',
        read=lambda j, t: profile(
            dig(j, "data", "matchedUser", "profile", "realName"),
            dig(j, "data", "matchedUser", "profile", "aboutMe"),
            dig(j, "data", "matchedUser", "profile", "userAvatar"),
            Rank=num(dig(j, "data", "matchedUser", "profile", "ranking")),
        ),
    ),
    Site(
        "Code", "Keybase", "https://keybase.io/{u}",
        "https://keybase.io/_/api/1.0/user/lookup.json?usernames={u}", must='"basics"', read=keybase,
    ),
    Site(
        "Code", "Scratch", "https://scratch.mit.edu/users/{u}/", "https://api.scratch.mit.edu/users/{u}",
        read=lambda j, t: profile(
            dig(j, "username"), dig(j, "profile", "bio"), dig(j, "profile", "images", "90x90"),
            Joined=short_date(dig(j, "history", "joined")), Country=dig(j, "profile", "country"),
        ),
    ),
    Site("Code", "Kaggle", "https://www.kaggle.com/{u}"),
    Site("Code", "HackerOne", "https://hackerone.com/{u}"),
    Site("Code", "Instructables", "https://www.instructables.com/member/{u}/"),
    # games
    Site(
        "Games", "Steam", "https://steamcommunity.com/id/{u}", "https://steamcommunity.com/id/{u}?xml=1",
        must="<steamID64>", read=steam,
    ),
    Site(
        "Games", "Chess.com", "https://www.chess.com/member/{u}", "https://api.chess.com/pub/player/{u}",
        read=lambda j, t: profile(
            dig(j, "name"), "", dig(j, "avatar"), Title=dig(j, "title"), Joined=short_date(dig(j, "joined")),
            Last_on=short_date(dig(j, "last_online")), Followers=num(dig(j, "followers")),
            Country=str(dig(j, "country")).split("/")[-1],
        ),
    ),
    Site(
        "Games", "Lichess", "https://lichess.org/@/{u}", "https://lichess.org/api/user/{u}",
        read=lambda j, t: profile(
            dig(j, "profile", "realName"), dig(j, "profile", "bio"), Joined=short_date(dig(j, "createdAt")),
            Last_on=short_date(dig(j, "seenAt")), Games=num(dig(j, "count", "all")),
            Country=dig(j, "profile", "flag"),
        ),
    ),
    Site(
        "Games", "Roblox", "https://www.roblox.com/search/users?keyword={u}",
        "https://users.roblox.com/v1/usernames/users",
        post='{"usernames":["{u}"],"excludeBannedUsers":false}', must="requestedUsername",
        read=lambda j, t: profile(dig(j, "data", 0, "displayName")),
    ),
    Site(
        "Games", "Minecraft", "https://namemc.com/profile/{u}",
        "https://api.mojang.com/users/profiles/minecraft/{u}", must='"id"',
        read=lambda j, t: profile(dig(j, "name"), "", f'https://mc-heads.net/avatar/{dig(j, "id")}/128.png'),
    ),
    Site(
        "Games", "Speedrun.com", "https://www.speedrun.com/users/{u}",
        "https://www.speedrun.com/api/v1/users/{u}",
        read=lambda j, t: profile(
            dig(j, "data", "names", "international"), "", dig(j, "data", "assets", "image", "uri"),
            Joined=short_date(dig(j, "data", "signup")),
            Country=dig(j, "data", "location", "country", "names", "international"),
            Twitch=dig(j, "data", "twitch", "uri"), YouTube=dig(j, "data", "youtube", "uri"),
        ),
    ),
    Site("Games", "osu!", "https://osu.ppy.sh/users/{u}"),
    Site("Games", "itch.io", "https://{u}.itch.io/"),
    Site(
        "Games", "Pokemon Showdown", "https://pokemonshowdown.com/users/{u}",
        "https://pokemonshowdown.com/users/{u}.json", must='"registertime":1',
        read=lambda j, t: profile(dig(j, "username"), Joined=short_date(dig(j, "registertime"))),
    ),
    Site(
        "Games", "Monkeytype", "https://monkeytype.com/profile/{u}",
        "https://api.monkeytype.com/users/{u}/profile",
        read=lambda j, t: profile(
            dig(j, "data", "name"), dig(j, "data", "details", "bio"),
            Joined=short_date(dig(j, "data", "addedAt")),
        ),
    ),
    # music, art, video
    Site("Music and art", "SoundCloud", "https://soundcloud.com/{u}"),
    Site("Music and art", "Spotify", "https://open.spotify.com/user/{u}"),
    Site(
        "Music and art", "Mixcloud", "https://www.mixcloud.com/{u}/", "https://api.mixcloud.com/{u}/",
        read=lambda j, t: profile(
            dig(j, "name"), dig(j, "biog"), dig(j, "pictures", "large"),
            Joined=short_date(dig(j, "created_time")), Followers=num(dig(j, "follower_count")),
            Says_they_live_in=dig(j, "city"),
        ),
    ),
    Site(
        "Music and art", "BandLab", "https://www.bandlab.com/{u}",
        "https://www.bandlab.com/api/v1.3/users/{u}",
        read=lambda j, t: profile(
            dig(j, "name"), dig(j, "about"), dig(j, "picture", "m"), Joined=short_date(dig(j, "createdOn"))
        ),
    ),
    Site("Music and art", "Audiomack", "https://audiomack.com/{u}", gone="<title>Audiomack - Music"),
    Site(
        "Music and art", "Dailymotion", "https://www.dailymotion.com/{u}",
        "https://api.dailymotion.com/user/{u}"
        "?fields=screenname,created_time,videos_total,followers_total,avatar_360_url,description",
        read=lambda j, t: profile(
            dig(j, "screenname"), dig(j, "description"), dig(j, "avatar_360_url"),
            Joined=short_date(dig(j, "created_time")), Videos=num(dig(j, "videos_total")),
            Followers=num(dig(j, "followers_total")),
        ),
    ),
    Site("Music and art", "Dribbble", "https://dribbble.com/{u}"),
    Site("Music and art", "DeviantArt", "https://www.deviantart.com/{u}"),
    # hobbies and money
    Site(
        "Hobbies", "Duolingo", "https://www.duolingo.com/profile/{u}",
        "https://www.duolingo.com/2017-06-30/users?username={u}", must='"username"',
        read=lambda j, t: profile(
            dig(j, "users", 0, "name"), dig(j, "users", 0, "bio"),
            Joined=short_date(dig(j, "users", 0, "creationDate")), Streak=num(dig(j, "users", 0, "streak")),
        ),
    ),
    Site(
        "Hobbies", "AniList", "https://anilist.co/user/{u}/", "https://graphql.anilist.co",
        post='{"query":"query{User(name:\\"{u}\\")'
        '{name about avatar{large} createdAt statistics{anime{count}}}}"}',
        must='"createdAt"',
        read=lambda j, t: profile(
            dig(j, "data", "User", "name"), "", dig(j, "data", "User", "avatar", "large"),
            Joined=short_date(dig(j, "data", "User", "createdAt")),
            Shows_watched=num(dig(j, "data", "User", "statistics", "anime", "count")),
        ),
    ),
    Site("Hobbies", "OpenStreetMap", "https://www.openstreetmap.org/user/{u}"),
    Site(
        "Hobbies", "iNaturalist", "https://www.inaturalist.org/people/{u}",
        "https://api.inaturalist.org/v1/users/{u}",
        read=lambda j, t: profile(
            dig(j, "results", 0, "name"), "", dig(j, "results", 0, "icon"),
            Joined=short_date(dig(j, "results", 0, "created_at")),
            Sightings=num(dig(j, "results", 0, "observations_count")),
        ),
    ),
    Site("Hobbies", "Poshmark", "https://poshmark.com/closet/{u}"),
    Site("Hobbies", "Gumroad", "https://{u}.gumroad.com/"),
    Site("Hobbies", "TradingView", "https://www.tradingview.com/u/{u}/"),
    Site("Hobbies", "Untappd", "https://untappd.com/user/{u}"),
    Site("Hobbies", "Geocaching", "https://www.geocaching.com/p/?u={u}", read=lambda j, t: profile()),
    Site("Hobbies", "Hackaday", "https://hackaday.io/{u}"),
]

# These sites block programs, or say no to them in robots.txt. Sonar gives you a button for each so you
# can look yourself.
BY_HAND = [
    ("Instagram", "https://www.instagram.com/{u}/"),
    ("Facebook", "https://www.facebook.com/{u}"),
    ("Threads", "https://www.threads.net/@{u}"),
    ("Pinterest", "https://www.pinterest.com/{u}/"),
    ("X", "https://x.com/{u}"),
    ("Reddit", "https://www.reddit.com/user/{u}"),
    ("Medium", "https://medium.com/@{u}"),
    ("Letterboxd", "https://letterboxd.com/{u}/"),
    ("Last.fm", "https://www.last.fm/user/{u}"),
    ("eBay", "https://www.ebay.com/usr/{u}"),
    ("Behance", "https://www.behance.net/{u}"),
    ("Ko-fi", "https://ko-fi.com/{u}"),
    ("Bandcamp", "https://{u}.bandcamp.com/"),
    ("Flickr", "https://www.flickr.com/people/{u}/"),
    ("Rumble", "https://rumble.com/user/{u}"),
    ("Buy Me a Coffee", "https://buymeacoffee.com/{u}"),
    ("Printables", "https://www.printables.com/@{u}"),
    ("Trello", "https://trello.com/u/{u}"),
    ("Lobsters", "https://lobste.rs/~{u}"),
    ("Farcaster", "https://farcaster.xyz/{u}"),
]
