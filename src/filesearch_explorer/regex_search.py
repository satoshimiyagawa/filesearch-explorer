"""Bounded regex on DB-normalized text only; never opens original files."""
import time
import regex

class RegexError(ValueError): pass

class RegexMatcher:
    def __init__(self, pattern, cancel=None, seconds=30):
        if not pattern or len(pattern)>512: raise RegexError('正規表現は1～512文字で指定してください。')
        try: self.pattern=regex.compile(pattern, regex.IGNORECASE|regex.VERSION0)
        except (regex.error, OverflowError, RecursionError) as e: raise RegexError('正規表現が不正です: '+str(e)) from e
        self.cancel=cancel; self.deadline=time.monotonic()+seconds
    def budget(self):
        if self.cancel is not None and self.cancel.is_set(): raise RegexError('検索を中断しました。')
        remaining=self.deadline-time.monotonic()
        if remaining<=0: raise RegexError('正規表現検索の時間上限に達しました。範囲を絞ってください。')
        return min(.1,remaining)
    def matches(self,text):
        try: return self.pattern.search(text or '',timeout=self.budget()) is not None
        except TimeoutError as e: raise RegexError('正規表現の照合がタイムアウトしました。パターンを簡略化してください。') from e
    def excerpts(self,body,limit=500):
        snippets=[];count=0
        try:
            for m in self.pattern.finditer(body,timeout=self.budget()):
                self.budget(); count+=1
                if len(snippets)<limit:
                    a=max(0,m.start()-85); end=min(m.end(),m.start()+500); b=min(len(body),end+85)
                    snippets.append(('…' if a else '',body[a:m.start()],body[m.start():end],body[end:b], '…' if b<len(body) else ''))
                if count>=10000: return snippets,count,True
        except TimeoutError as e: raise RegexError('正規表現プレビューがタイムアウトしました。') from e
        return snippets,count,False
