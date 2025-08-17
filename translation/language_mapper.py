# Language codes mapping (based on original repository structure)
LANGUAGE_CODES = {
    'english': 'en',
    'spanish': 'es',
    'french': 'fr',
    'german': 'de',
    'italian': 'it',
    'portuguese': 'pt',
    'russian': 'ru',
    'japanese': 'ja',
    'korean': 'ko',
    'chinese': 'zh',
    'hindi': 'hi',
    'arabic': 'ar',
    'dutch': 'nl',
    'swedish': 'sv',
    'norwegian': 'no',
    'danish': 'da',
    'finnish': 'fi',
    'turkish': 'tr',
    'greek': 'el',
    'polish': 'pl',
    'czech': 'cs',
    'hungarian': 'hu',
    'romanian': 'ro',
    'bulgarian': 'bg',
    'croatian': 'hr',
    'slovak': 'sk',
    'slovenian': 'sl',
    'lithuanian': 'lt',
    'latvian': 'lv',
    'estonian': 'et',
    'ukrainian': 'uk',
    'vietnamese': 'vi',
    'thai': 'th',
    'indonesian': 'id',
    'malay': 'ms',
    'tagalog': 'tl',
    'bengali': 'bn',
    'tamil': 'ta',
    'telugu': 'te',
    'gujarati': 'gu',
    'kannada': 'kn',
    'malayalam': 'ml',
    'punjabi': 'pa',
    'urdu': 'ur'
}

def get_language_code(language_name: str) -> str:
    """Get language code from language name"""
    return LANGUAGE_CODES.get(language_name.lower(), 'en')

def get_supported_languages() -> dict:
    """Get all supported languages"""
    return LANGUAGE_CODES
