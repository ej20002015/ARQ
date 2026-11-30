#include "service.h"

#include <ARQUtils/algos.h>
#include <ARQCore/refdata_meta.h>
#include <ARQCore/refdata_live.h>

void RefDataAuditProjectorService::onStartup()
{
	m_entities = Algos::makeEffectiveSet( m_config.entities, RD::Meta::getAllNames(), m_config.disabledEntities );

	m_backoffPolicy = BackoffPolicy( m_config.dbBackoffPolicy );

	m_serialiser    = SerialiserFactory::inst().create( SerialiserFactory::SerialiserImpl::Protobuf );
	m_auditRDSource = RD::SourceFactory::inst().create( m_config.auditDSH );

	StreamConsumerOptions opts( "RefDataAuditProjector::UpdateConsumer",
								"ARQ.RefData.AuditProjectors",
								StreamConsumerOptions::FetchPreset::HighThroughput,
								StreamConsumerOptions::AutoCommitOffsets::Disabled,
								StreamConsumerOptions::AutoOffsetReset::Earliest,
								StreamConsumerOptions::IsolationLevel::ReadCommitted );
	m_updateConsumer = StreamingServiceFactory::inst().createConsumer( m_config.streamSvcDSH, opts );

	const auto updateTopics = m_entities
		| std::views::transform( [] ( const std::string_view entityName ) { return std::string( RD::getUpdateTopic( entityName ) ); } )
		| std::ranges::to<std::set>();
	m_updateConsumer->subscribe( updateTopics );

	StreamProducerOptions prodOpts( "RefDataAuditProjector::DLQProducer",
									StreamProducerOptions::Preset::HighThroughput );
	m_dlqProducer = StreamingServiceFactory::inst().createProducer( m_config.streamSvcDSH, prodOpts );

	m_messagingService = MessagingServiceFactory::inst().create( m_config.msgSvcDSH );
}

void RefDataAuditProjectorService::onShutdown()
{
	m_updateConsumer.reset();
	m_dlqProducer.reset();
	m_auditRDSource.reset();
	m_serialiser.reset();
}

void RefDataAuditProjectorService::run()
{
	RD::RecordCollection rcdColl;
	
	while( shouldRun() )
	{
		rcdColl.clear();

		auto msgBatch = m_updateConsumer->poll( 2s, StreamConsumerReadHeaders::SKIP_HEADERS );
		if( msgBatch->empty() )
			continue;

		processMsgBatch( std::move( msgBatch ), rcdColl );

		const bool allInserted = insertIntoAuditDB( rcdColl );

		if( allInserted )
			m_updateConsumer->commitOffsets();
		else
			throw ARQException( "Failed to insert all records into audit DB - exiting" );

		publishToMessagingService( rcdColl );
	}
}

void RefDataAuditProjectorService::registerConfigOptions( Cfg::ConfigWrangler& cfg )
{
	cfg.add( m_config.streamSvcDSH,     "--streamServiceDSH", "The DSH of the streaming service to read updates from" );
	cfg.add( m_config.auditDSH,         "--auditDSH",         "The DSH of the audit DB to write updates to" );
	cfg.add( m_config.msgSvcDSH,        "--msgSvcDSH",        "The DSH of the messaging service to publish updates to" );
	cfg.add( m_config.entities,         "--entities",         "The set of reference data entities to process updates for. If empty, subscribes to all entities." );
	cfg.add( m_config.disabledEntities, "--disabledEntities", "The set of reference data entities to NOT process updates for." );
	cfg.add( m_config.dbBackoffPolicy,  "--dbBackoffPolicy",  "The backoff policy to use when retrying saves to the audit DB\n" + std::string( BackoffPolicy::HelpText ) );
}

void RefDataAuditProjectorService::processMsgBatch( std::unique_ptr<IStreamConsumerMessageBatch> msgBatch, RD::RecordCollection& rcdColl )
{
	Log( Module::EXE ).debug( "Processing {} update messages", msgBatch->size() );

	bool anyDLQ = false;
	for( const StreamConsumerMessageView& msg : *msgBatch )
	{
		ARQ_DO_IN_TRY( arqExc, errMsg );
		{
			const std::string_view entityName = RD::getEntityNameFromUpdateTopic( msg.topic );
			RD::dispatch( entityName, [this, &msg, &rcdColl] <RD::c_RefData T> ()
			{
				auto rcd = m_serialiser->deserialise<RD::Record<T>>( msg.data );
				rcdColl.get<RD::Record<T>>().push_back( std::move( rcd ) );
			} );
		}
		ARQ_END_TRY_AND_CATCH( arqExc, errMsg );

		bool toDLQ = false;
		if( arqExc.what().size() )
		{
			Log( Module::EXE ).error( arqExc, "Exception thrown when processing message so sending to DLQ [{}]", msg.idStr() );
			toDLQ = true;
		}
		else if( errMsg.size() )
		{
			Log( Module::EXE ).error( "Exception thrown when processing message so sending to DLQ [{}] - what: {}", msg.idStr(), errMsg );
			toDLQ = true;
		}

		if( toDLQ )
		{
			anyDLQ = true;
			const std::string key = msg.key.has_value() ? msg.key->data() : "NO_KEY";
			m_dlqProducer->send( StreamProducerMessage{
				.topic = std::format( "{}.DLQ", msg.topic ),
				.id = msg.offset,
				.key = key,
				.data = msg.data
			} );
		}
	}

	if( anyDLQ )
		m_dlqProducer->flush();
}

bool RefDataAuditProjectorService::insertIntoAuditDB( const RD::RecordCollection& rcdColl )
{
	bool allInserted = true;
	rcdColl.visitVectors( [this, &allInserted] <RD::c_RefData T> ( const std::vector<RD::Record<T>>& recordsVec )
	{
		if( recordsVec.empty() )
			return;

		bool inserted = false;
		m_backoffPolicy.reset();
		while( shouldRun() && !inserted )
		{
			try
			{
				Log( Module::EXE ).debug( "Inserting {} {} refdata entities into the audit DB", recordsVec.size(), RD::Traits<T>::name() );
				m_auditRDSource->insert( recordsVec );
				inserted = true;
			}
			catch( ARQException& e )
			{
				auto delayTimeOpt = m_backoffPolicy.nextDelay();
				if( delayTimeOpt )
				{
					Log( Module::EXE ).error( e, "Exception thrown when inserting {} refdata entities into the audit DB - trying again in {}ms ({})",
											  RD::Traits<T>::name(), *delayTimeOpt, m_backoffPolicy.attemptStr() );
					std::this_thread::sleep_for( *delayTimeOpt );
				}
				else
				{
					auto errMsg = std::format( "Exception thrown when inserting {} refdata entities into the audit DB - max save attempts exceeded - STOPPING SERVICE!",
											   RD::Traits<T>::name() );
					Log( Module::EXE ).critical( "{}", errMsg );
					e.str() += " - " + errMsg;
					throw;
				}
			}
		}

		allInserted &= inserted;
	} );

	return allInserted;
}

// This will probably live in a RefDataLiveProjector in the future, but for now we've only got audit
void RefDataAuditProjectorService::publishToMessagingService( const RD::RecordCollection& rcdColl )
{
	rcdColl.visitVectors( [this] <RD::c_RefData T> ( const std::vector<RD::Record<T>>&recordsVec )
	{
		if( recordsVec.empty() )
			return;

		m_backoffPolicy.reset();
		while( shouldRun() )
		{
			try
			{
				const std::string_view entityName = RD::Traits<T>::name();
				Message msg{
					.data = Buffer( entityName.data(), entityName.size() )
				};

				Log( Module::EXE ).debug( "Publishing {} refdata entity updated notification to the messaging service", entityName );
				m_messagingService->publish( RD::LiveRefDataUpdater::UPDATE_TOPIC, msg );

				break;
			}
			catch( ARQException& e )
			{
				auto delayTimeOpt = m_backoffPolicy.nextDelay();
				if( delayTimeOpt )
				{
					Log( Module::EXE ).error( e, "Exception thrown when publishing refdata update notification - trying again in {}ms ({})", *delayTimeOpt, m_backoffPolicy.attemptStr() );
					std::this_thread::sleep_for( *delayTimeOpt );
				}
				else
				{
					static constexpr std::string_view errMsg = "Exception thrown when publishing refdata update notification - max publish attempts exceeded - STOPPING SERVICE!";
					Log( Module::EXE ).critical( errMsg );
					e.str() += " - " + std::string( errMsg );
					throw;
				}
			}
		}
	} );
}
