#pragma once
#include <ARQMarket/dll.h>

#include <ARQCore/messaging_service.h>
#include <ARQCore/stream_offset_source.h>
#include <ARQCore/serialiser.h>
#include <ARQMarket/mktdata_source.h>
#include <ARQMarket/mktdata_live_store.h>
#include <ARQMarket/market.h>

#include <utility>

namespace ARQ::MD
{

class LiveMarketUpdater : public std::enable_shared_from_this<LiveMarketUpdater>
{
public:
	struct Params
	{
		const std::shared_ptr<Market>& mkt;
		const std::string_view         mktSrcDSH;
		const std::string_view         msgSvcDSH;
		const MarketName&              mktName;
		const TIDSet&                  mktSrcTIDSet;
		const TIDSet&                  msgTIDSet;
	};

	enum class State
	{
		INIT,
		BUFFERING,
		LIVE
	};

private:
	struct Passkey {};

	class SubHandler final : public ISubscriptionHandler
	{
	public:
		SubHandler( std::weak_ptr<LiveMarketUpdater> owner, std::string desc )
			: m_owner( std::move( owner ) )
			, m_desc( std::move( desc ) )
		{
		}

		void onMsg( Message&& msg ) override
		{
			if( const auto owner = m_owner.lock() )
				owner->onMsg( std::move( msg ) );
		}

		[[nodiscard]] std::string_view getDesc() const override { return m_desc; }

	private:
		std::weak_ptr<LiveMarketUpdater> m_owner;
		std::string                      m_desc;
	};

public:
	LiveMarketUpdater( Passkey, Params&& params )
		: m_mkt( params.mkt )
		, m_mktSrcDSH( params.mktSrcDSH )
		, m_msgSvc( MessagingServiceFactory::inst().create( params.msgSvcDSH ) )
		, m_mktName( params.mktName )
		, m_mktSrcTIDSet( params.mktSrcTIDSet )
		, m_msgTIDSet( params.msgTIDSet )
		, m_state( State::INIT )
		, m_serialiser( SerialiserFactory::inst().create( SerialiserFactory::SerialiserImpl::Protobuf ) )
	{
	}

	static std::shared_ptr<LiveMarketUpdater> create( Params&& params )
	{
		return std::make_shared<LiveMarketUpdater>( Passkey(), std::move( params ) );
	}

	ARQMarket_API void start();
	ARQMarket_API void stop();

	[[nodiscard]] ARQMarket_API const std::shared_ptr<Market>& market() { return m_mkt; }

	static constexpr std::string_view SUB_TOPIC_PFX = "ARQ.MktData.Current.";

private:
	ARQMarket_API void onMsg( Message&& msg );
	void applyUpdate( MarketUpdateBatch&& updateBatch );

private:
	std::shared_ptr<Market>            m_mkt;
	std::string                        m_mktSrcDSH;
	std::shared_ptr<IMessagingService> m_msgSvc;
	MarketName                         m_mktName;
	TIDSet                             m_mktSrcTIDSet;
	TIDSet                             m_msgTIDSet;

	std::atomic<State>                 m_state;
	StreamTopicPartitionOffsets        m_offsets;

	std::shared_ptr<Serialiser>        m_serialiser;
	std::unique_ptr<ISubscription>     m_msgSub;
	std::vector<MarketUpdateBatch>     m_bufferedUpdates;
	std::mutex                         m_bufferedUpdatesMutex;
};

class LiveMarket
{
public:
	using Snapshot = Market::Snapshot;

	explicit LiveMarket( std::shared_ptr<LiveMarketUpdater> updater )
		: m_updater( std::move( updater ) )
	{
		if( !m_updater || !m_updater->market() )
			throw ARQException( "LiveMarket requires an updater attached to a market" );
	}

	void start() { m_updater->start(); }
	void stop()  { m_updater->stop(); }

	[[nodiscard]] std::shared_ptr<const Snapshot> snapshot() const
	{
		return m_updater->market()->snapshot();
	}

	void update( RecordCollection&& records )
	{
		m_updater->market()->update( std::move( records ) );
	}

private:
	std::shared_ptr<LiveMarketUpdater> m_updater;
};

}
