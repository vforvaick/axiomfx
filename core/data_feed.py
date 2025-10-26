"""
Real-time data feed for AxiomFX trading system.

Supports multiple data providers: TrueFX, OANDA, Interactive Brokers.
"""

import asyncio
from abc import ABC, abstractmethod
from typing import Optional, Dict, List, Callable, Any
from datetime import datetime
from collections import deque
import json

import pandas as pd
import aiohttp
import websockets
from loguru import logger

from .data_utils import format_pair, DateTimeUtils


class TickData:
    """Represents a single tick."""
    
    def __init__(
        self,
        pair: str,
        timestamp: datetime,
        bid: float,
        ask: float,
        volume: Optional[float] = None
    ):
        self.pair = pair
        self.timestamp = timestamp
        self.bid = bid
        self.ask = ask
        self.volume = volume
        self.mid = (bid + ask) / 2
        self.spread = ask - bid
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "pair": self.pair,
            "timestamp": self.timestamp,
            "bid": self.bid,
            "ask": self.ask,
            "mid": self.mid,
            "spread": self.spread,
            "volume": self.volume
        }
    
    def __repr__(self) -> str:
        return (
            f"TickData(pair={self.pair}, timestamp={self.timestamp}, "
            f"bid={self.bid:.5f}, ask={self.ask:.5f}, spread={self.spread:.5f})"
        )


class DataFeedBase(ABC):
    """Abstract base class for data feeds."""
    
    def __init__(self, pairs: List[str], buffer_size: int = 1000):
        """
        Initialize data feed.
        
        Args:
            pairs: List of trading pairs to subscribe to
            buffer_size: Size of tick buffer per pair
        """
        self.pairs = [format_pair(p) for p in pairs]
        self.buffer_size = buffer_size
        self.buffers: Dict[str, deque] = {
            pair: deque(maxlen=buffer_size) for pair in self.pairs
        }
        self.callbacks: List[Callable] = []
        self.is_running = False
        self._tasks: List[asyncio.Task] = []
    
    @abstractmethod
    async def connect(self) -> None:
        """Establish connection to data provider."""
        pass
    
    @abstractmethod
    async def disconnect(self) -> None:
        """Close connection to data provider."""
        pass
    
    @abstractmethod
    async def subscribe(self, pairs: List[str]) -> None:
        """Subscribe to additional pairs."""
        pass
    
    @abstractmethod
    async def _receive_data(self) -> None:
        """Receive and process data from provider."""
        pass
    
    def add_callback(self, callback: Callable[[TickData], None]) -> None:
        """
        Add callback function to be called on each tick.
        
        Args:
            callback: Function that takes TickData as argument
        """
        self.callbacks.append(callback)
        logger.info(f"Added callback: {callback.__name__}")
    
    def _process_tick(self, tick: TickData) -> None:
        """
        Process incoming tick.
        
        Args:
            tick: TickData object
        """
        # Add to buffer
        if tick.pair in self.buffers:
            self.buffers[tick.pair].append(tick)
        
        # Call callbacks
        for callback in self.callbacks:
            try:
                callback(tick)
            except Exception as e:
                logger.error(f"Error in callback {callback.__name__}: {e}")
    
    def get_latest_tick(self, pair: str) -> Optional[TickData]:
        """Get most recent tick for pair."""
        pair = format_pair(pair)
        if pair in self.buffers and len(self.buffers[pair]) > 0:
            return self.buffers[pair][-1]
        return None
    
    def get_recent_ticks(self, pair: str, n: int = 100) -> List[TickData]:
        """Get n most recent ticks for pair."""
        pair = format_pair(pair)
        if pair in self.buffers:
            return list(self.buffers[pair])[-n:]
        return []
    
    def get_ticks_as_dataframe(self, pair: str, n: Optional[int] = None) -> pd.DataFrame:
        """
        Get recent ticks as DataFrame.
        
        Args:
            pair: Trading pair
            n: Number of recent ticks (None for all buffered)
            
        Returns:
            DataFrame with tick data
        """
        ticks = self.get_recent_ticks(pair, n or self.buffer_size)
        if not ticks:
            return pd.DataFrame()
        
        data = [tick.to_dict() for tick in ticks]
        return pd.DataFrame(data)
    
    async def start(self) -> None:
        """Start receiving data."""
        if self.is_running:
            logger.warning("Data feed already running")
            return
        
        logger.info(f"Starting data feed for {len(self.pairs)} pairs")
        self.is_running = True
        
        await self.connect()
        
        # Start receiving data
        task = asyncio.create_task(self._receive_data())
        self._tasks.append(task)
    
    async def stop(self) -> None:
        """Stop receiving data."""
        if not self.is_running:
            return
        
        logger.info("Stopping data feed")
        self.is_running = False
        
        # Cancel tasks
        for task in self._tasks:
            task.cancel()
        
        # Wait for tasks to finish
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        
        await self.disconnect()


class TrueFXFeed(DataFeedBase):
    """
    TrueFX real-time data feed (free tier).
    
    Provides real-time bid/ask prices for major FX pairs.
    """
    
    API_URL = "https://webrates.truefx.com/rates"
    
    def __init__(
        self,
        pairs: List[str],
        username: Optional[str] = None,
        password: Optional[str] = None,
        buffer_size: int = 1000,
        update_interval: float = 1.0
    ):
        """
        Initialize TrueFX feed.
        
        Args:
            pairs: Trading pairs (e.g., ['EUR/USD', 'GBP/USD'])
            username: TrueFX username (optional for free tier)
            password: TrueFX password (optional for free tier)
            buffer_size: Tick buffer size
            update_interval: Polling interval in seconds
        """
        super().__init__(pairs, buffer_size)
        self.username = username
        self.password = password
        self.update_interval = update_interval
        self.session: Optional[aiohttp.ClientSession] = None
        self.session_id: Optional[str] = None
    
    async def connect(self) -> None:
        """Connect to TrueFX."""
        self.session = aiohttp.ClientSession()
        
        # Get session ID if credentials provided
        if self.username and self.password:
            params = {
                "u": self.username,
                "p": self.password,
                "q": "ozrate",
                "c": ",".join([p.replace("/", "") for p in self.pairs]),
                "f": "csv"
            }
            
            async with self.session.get(self.API_URL, params=params) as response:
                if response.status == 200:
                    self.session_id = await response.text()
                    logger.info("Connected to TrueFX with authentication")
                else:
                    logger.warning("TrueFX authentication failed, using unauthenticated mode")
        else:
            logger.info("Connected to TrueFX (unauthenticated)")
    
    async def disconnect(self) -> None:
        """Disconnect from TrueFX."""
        if self.session:
            await self.session.close()
            self.session = None
        logger.info("Disconnected from TrueFX")
    
    async def subscribe(self, pairs: List[str]) -> None:
        """Subscribe to additional pairs."""
        new_pairs = [format_pair(p) for p in pairs]
        self.pairs.extend(new_pairs)
        
        for pair in new_pairs:
            if pair not in self.buffers:
                self.buffers[pair] = deque(maxlen=self.buffer_size)
        
        logger.info(f"Subscribed to additional pairs: {new_pairs}")
    
    async def _receive_data(self) -> None:
        """Poll TrueFX API for updates."""
        while self.is_running:
            try:
                # Build request parameters
                params = {
                    "f": "csv",
                    "c": ",".join([p.replace("/", "") for p in self.pairs])
                }
                
                if self.session_id:
                    params["id"] = self.session_id
                
                # Make request
                async with self.session.get(self.API_URL, params=params) as response:
                    if response.status == 200:
                        data = await response.text()
                        self._parse_truefx_data(data)
                    else:
                        logger.warning(f"TrueFX request failed: {response.status}")
                
                # Wait before next poll
                await asyncio.sleep(self.update_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error receiving TrueFX data: {e}")
                await asyncio.sleep(5)  # Wait before retry
    
    def _parse_truefx_data(self, data: str) -> None:
        """
        Parse TrueFX CSV data.
        
        Format: EUR/USD,1704123456789,1.10123,1.10145,1.10125,1.10147,...
        """
        if not data:
            return
        
        timestamp = datetime.utcnow()
        
        for line in data.strip().split("\n"):
            try:
                parts = line.split(",")
                if len(parts) < 4:
                    continue
                
                pair = format_pair(parts[0])
                # TrueFX provides bid/ask with fractional pips
                bid = float(parts[2] + parts[3][-2:])  # Combine whole and fractional
                ask = float(parts[4] + parts[5][-2:])
                
                tick = TickData(
                    pair=pair,
                    timestamp=timestamp,
                    bid=bid,
                    ask=ask
                )
                
                self._process_tick(tick)
                
            except Exception as e:
                logger.error(f"Error parsing TrueFX line '{line}': {e}")


class OANDAFeed(DataFeedBase):
    """
    OANDA streaming API feed.
    
    Provides real-time tick data for OANDA accounts.
    """
    
    STREAM_URL = "https://stream-fxtrade.oanda.com/v3/accounts/{account_id}/pricing/stream"
    PRACTICE_STREAM_URL = "https://stream-fxpractice.oanda.com/v3/accounts/{account_id}/pricing/stream"
    
    def __init__(
        self,
        pairs: List[str],
        api_key: str,
        account_id: str,
        practice: bool = True,
        buffer_size: int = 1000
    ):
        """
        Initialize OANDA feed.
        
        Args:
            pairs: Trading pairs (e.g., ['EUR_USD', 'GBP_USD'])
            api_key: OANDA API key
            account_id: OANDA account ID
            practice: Use practice account
            buffer_size: Tick buffer size
        """
        super().__init__(pairs, buffer_size)
        self.api_key = api_key
        self.account_id = account_id
        self.practice = practice
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def connect(self) -> None:
        """Connect to OANDA streaming API."""
        self.session = aiohttp.ClientSession()
        logger.info("Connected to OANDA")
    
    async def disconnect(self) -> None:
        """Disconnect from OANDA."""
        if self.session:
            await self.session.close()
            self.session = None
        logger.info("Disconnected from OANDA")
    
    async def subscribe(self, pairs: List[str]) -> None:
        """Subscribe to additional pairs."""
        # OANDA requires reconnection to add new instruments
        new_pairs = [format_pair(p) for p in pairs]
        self.pairs.extend(new_pairs)
        
        for pair in new_pairs:
            if pair not in self.buffers:
                self.buffers[pair] = deque(maxlen=self.buffer_size)
        
        logger.info(f"Subscribed to additional pairs: {new_pairs}")
        logger.warning("OANDA requires reconnection for new subscriptions")
    
    async def _receive_data(self) -> None:
        """Receive streaming data from OANDA."""
        url = (self.PRACTICE_STREAM_URL if self.practice else self.STREAM_URL).format(
            account_id=self.account_id
        )
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        params = {
            "instruments": ",".join(self.pairs)
        }
        
        while self.is_running:
            try:
                async with self.session.get(
                    url, 
                    headers=headers, 
                    params=params
                ) as response:
                    if response.status != 200:
                        logger.error(f"OANDA stream failed: {response.status}")
                        await asyncio.sleep(5)
                        continue
                    
                    async for line in response.content:
                        if not self.is_running:
                            break
                        
                        try:
                            data = json.loads(line.decode('utf-8'))
                            if data.get("type") == "PRICE":
                                self._parse_oanda_tick(data)
                        except json.JSONDecodeError:
                            continue
                        except Exception as e:
                            logger.error(f"Error parsing OANDA data: {e}")
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in OANDA stream: {e}")
                await asyncio.sleep(5)  # Wait before reconnect
    
    def _parse_oanda_tick(self, data: Dict[str, Any]) -> None:
        """Parse OANDA tick data."""
        try:
            pair = format_pair(data["instrument"])
            timestamp = datetime.fromisoformat(data["time"].replace("Z", "+00:00"))
            
            bids = data.get("bids", [])
            asks = data.get("asks", [])
            
            if bids and asks:
                bid = float(bids[0]["price"])
                ask = float(asks[0]["price"])
                
                tick = TickData(
                    pair=pair,
                    timestamp=timestamp,
                    bid=bid,
                    ask=ask
                )
                
                self._process_tick(tick)
                
        except Exception as e:
            logger.error(f"Error parsing OANDA tick: {e}")


class DataFeedManager:
    """
    Manages multiple data feeds.
    
    Coordinates feeds from different providers and aggregates data.
    """
    
    def __init__(self):
        """Initialize feed manager."""
        self.feeds: Dict[str, DataFeedBase] = {}
        self.is_running = False
    
    def add_feed(self, name: str, feed: DataFeedBase) -> None:
        """
        Add a data feed.
        
        Args:
            name: Feed identifier
            feed: DataFeedBase instance
        """
        self.feeds[name] = feed
        logger.info(f"Added feed: {name}")
    
    def remove_feed(self, name: str) -> None:
        """Remove a data feed."""
        if name in self.feeds:
            del self.feeds[name]
            logger.info(f"Removed feed: {name}")
    
    async def start_all(self) -> None:
        """Start all feeds."""
        logger.info(f"Starting {len(self.feeds)} feeds")
        
        tasks = []
        for name, feed in self.feeds.items():
            logger.info(f"Starting feed: {name}")
            task = asyncio.create_task(feed.start())
            tasks.append(task)
        
        await asyncio.gather(*tasks)
        self.is_running = True
        logger.info("All feeds started")
    
    async def stop_all(self) -> None:
        """Stop all feeds."""
        logger.info("Stopping all feeds")
        
        tasks = []
        for name, feed in self.feeds.items():
            logger.info(f"Stopping feed: {name}")
            task = asyncio.create_task(feed.stop())
            tasks.append(task)
        
        await asyncio.gather(*tasks)
        self.is_running = False
        logger.info("All feeds stopped")
    
    def get_latest_tick(self, pair: str) -> Optional[TickData]:
        """Get latest tick from any feed."""
        for feed in self.feeds.values():
            tick = feed.get_latest_tick(pair)
            if tick:
                return tick
        return None
    
    def get_all_ticks(self, pair: str, n: int = 100) -> List[TickData]:
        """Get recent ticks from all feeds."""
        all_ticks = []
        for feed in self.feeds.values():
            ticks = feed.get_recent_ticks(pair, n)
            all_ticks.extend(ticks)
        
        # Sort by timestamp
        all_ticks.sort(key=lambda t: t.timestamp)
        
        return all_ticks[-n:]
    
    def add_callback_to_all(self, callback: Callable[[TickData], None]) -> None:
        """Add callback to all feeds."""
        for feed in self.feeds.values():
            feed.add_callback(callback)


# Example usage functions
async def example_truefx():
    """Example: Using TrueFX feed."""
    # Define callback
    def on_tick(tick: TickData):
        logger.info(f"Received tick: {tick}")
    
    # Create feed
    feed = TrueFXFeed(
        pairs=["EUR/USD", "GBP/USD", "USD/JPY"],
        update_interval=1.0
    )
    
    # Add callback
    feed.add_callback(on_tick)
    
    # Start feed
    await feed.start()
    
    # Run for 60 seconds
    await asyncio.sleep(60)
    
    # Get recent data
    df = feed.get_ticks_as_dataframe("EURUSD", n=100)
    logger.info(f"Collected {len(df)} ticks for EUR/USD")
    
    # Stop feed
    await feed.stop()


async def example_multiple_feeds():
    """Example: Using multiple feeds."""
    # Create manager
    manager = DataFeedManager()
    
    # Add TrueFX feed
    truefx = TrueFXFeed(
        pairs=["EUR/USD", "GBP/USD"],
        update_interval=1.0
    )
    manager.add_feed("truefx", truefx)
    
    # Define callback
    def on_tick(tick: TickData):
        logger.info(f"[{tick.pair}] Bid: {tick.bid:.5f}, Ask: {tick.ask:.5f}")
    
    # Add callback to all feeds
    manager.add_callback_to_all(on_tick)
    
    # Start all feeds
    await manager.start_all()
    
    # Run
    await asyncio.sleep(60)
    
    # Stop all
    await manager.stop_all()


if __name__ == "__main__":
    # Run example
    asyncio.run(example_truefx())
