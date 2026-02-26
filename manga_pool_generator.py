import aiohttp
import asyncio
import random
import json
import time
import ftplib
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()  # Load FTP credentials from .env

class MangaPoolGenerator:
    def __init__(self):
        self.api_url = "https://graphql.anilist.co"
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        # Configuration
        self.min_id = 1
        self.max_id = 200000
        self.pool_size = 5000
        self.batch_size = 30
        self.output_file = "manga_pool.json"
        
        # FTP Settings
        self.ftp_host = os.getenv("FTP_HOST", "ftpupload.net")
        self.ftp_user = os.getenv("FTP_USER")
        self.ftp_pass = os.getenv("FTP_PASS")
        self.ftp_path = os.getenv("FTP_PATH", "/htdocs")
        
        # Storage
        self.valid_ids = []
        self.checked_ids = set()
        self.stats = {
            "total_checked": 0,
            "total_valid": 0,
            "start_time": time.time()
        }
        
        # Load existing pool
        self.load_existing_pool()
    
    def load_existing_pool(self):
        """Load previously found IDs"""
        try:
            if os.path.exists(self.output_file):
                with open(self.output_file, 'r') as f:
                    data = json.load(f)
                    self.valid_ids = data.get('valid_ids', [])
                    self.stats["total_valid"] = len(self.valid_ids)
                    print(f"Loaded {len(self.valid_ids)} existing IDs")
        except Exception as e:
            print(f"Could not load existing pool: {e}")
    
    async def check_id_exists(self, session, manga_id: int) -> bool:
        """Check if a manga ID exists on AniList"""
        query = """
        query ($id: Int) {
            Media(id: $id, type: MANGA) {
                id
            }
        }
        """
        variables = {"id": manga_id}
        
        try:
            async with session.post(
                self.api_url,
                json={"query": query, "variables": variables},
                headers=self.headers,
                timeout=5
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    exists = data.get('data', {}).get('Media') is not None
                    
                    self.stats["total_checked"] += 1
                    if exists:
                        self.stats["total_valid"] += 1
                    
                    return exists
                return False
        except Exception as e:
            print(f"Error checking ID {manga_id}: {e}")
            return False
    
    async def discover_ids(self, session):
        """Discover new valid IDs"""
        if len(self.valid_ids) >= self.pool_size:
            return
        
        print(f"Discovering new IDs... Current: {len(self.valid_ids)}/{self.pool_size}")
        
        # Generate batch of random IDs
        batch = []
        for _ in range(self.batch_size):
            rand_id = random.randint(self.min_id, self.max_id)
            if rand_id not in self.checked_ids:
                batch.append(rand_id)
                self.checked_ids.add(rand_id)
        
        if not batch:
            return
        
        # Check IDs with delay
        for manga_id in batch:
            if await self.check_id_exists(session, manga_id):
                self.valid_ids.append(manga_id)
                print(f"✓ Found: {manga_id} ({len(self.valid_ids)}/{self.pool_size})")
            
            await asyncio.sleep(0.3)  # Rate limit protection
    
    def upload_via_ftp(self):
        """Upload the JSON file to web server via FTP"""
        try:
            # Connect to FTP
            ftp = ftplib.FTP(self.ftp_host)
            ftp.login(self.ftp_user, self.ftp_pass)
            
            # Navigate to web root
            ftp.cwd(self.ftp_path)
            
            # Upload file
            with open(self.output_file, 'rb') as f:
                ftp.storbinary(f'STOR {self.output_file}', f)
            
            ftp.quit()
            print(f"✓ Uploaded to https://isitkindainsideme.lovestoblog.com/{self.output_file}")
            return True
            
        except Exception as e:
            print(f"✗ FTP upload failed: {e}")
            return False
    
    async def upload_pool(self):
        """Save and upload the current pool"""
        # Prepare data with metadata
        pool_data = {
            "last_updated": datetime.now().isoformat(),
            "total_ids": len(self.valid_ids),
            "valid_ids": self.valid_ids,
            "stats": {
                "total_checked": self.stats["total_checked"],
                "total_valid": self.stats["total_valid"],
                "success_rate": round((self.stats["total_valid"]/max(1,self.stats["total_checked"]))*100, 1)
            }
        }
        
        # Save locally
        with open(self.output_file, 'w') as f:
            json.dump(pool_data, f, indent=2)
        print(f"✓ Saved {len(self.valid_ids)} IDs locally")
        
        # Upload via FTP
        self.upload_via_ftp()
    
    async def run_forever(self):
        """Main loop that runs continuously"""
        print("Starting manga pool generator...")
        print(f"Target: {self.pool_size} IDs")
        print(f"Website: https://isitkindainsideme.lovestoblog.com/{self.output_file}")
        
        async with aiohttp.ClientSession() as session:
            while True:
                try:
                    # Discover new IDs if pool isn't full
                    if len(self.valid_ids) < self.pool_size:
                        await self.discover_ids(session)
                    
                    # Upload every 15 minutes
                    await self.upload_pool()
                    
                    # Status report
                    print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]")
                    print(f"Pool: {len(self.valid_ids)}/{self.pool_size}")
                    print(f"Stats: Checked {self.stats['total_checked']}, Found {self.stats['total_valid']}")
                    print(f"Success rate: {self.stats['total_valid']/max(1,self.stats['total_checked'])*100:.1f}%")
                    print("Waiting 15 minutes...\n")
                    
                    await asyncio.sleep(900)  # 15 minutes
                    
                except Exception as e:
                    print(f"Error in main loop: {e}")
                    await asyncio.sleep(60)

async def main():
    generator = MangaPoolGenerator()
    await generator.run_forever()

if __name__ == "__main__":
    asyncio.run(main())